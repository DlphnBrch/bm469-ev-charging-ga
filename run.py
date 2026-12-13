import argparse
from pathlib import Path
import statistics
import pandas as pd
from config import ExperimentConfig
from src.data_loader import read_acn_records, prepare_sessions
from src.ga import GARunResult, is_better, run_genetic_algorithm
from src.baselines import independent_cost_lower_bound, run_fcfs, run_edf
from src.simulation import EPSILON, EvaluationResult, evaluate_chromosome, repair_chromosome


PROJECT_ROOT = Path(__file__).resolve().parent
DEFAULT_DATA = PROJECT_ROOT / "data" / "raw" / "acn_sessions.json"


def check_simulation(sessions, cfg, origin_hour):
    """Aynı oturumlar için onarım öncesi ve sonrası kısıtları gösterir."""
    earliest = [s.arrival_slot for s in sessions]
    repaired = repair_chromosome(earliest, sessions, cfg)
    print(f"\nAnlık güç sınırı {cfg.grid_power_limit_kw:g} kW. Bu kontrolde GA çalışmaz.")
    for label, plan in (("En erken başlangıçlar", earliest), ("Onarım sonrası", repaired)):
        ev = evaluate_chromosome(plan, sessions, cfg, origin_hour)
        print(f"\n{label} — {'geçerli' if ev.is_valid else 'geçersiz'}")
        print(f"  Planlanan enerji {ev.delivered_kwh:.3f} kWh, açık {ev.unmet_kwh:.3f} kWh")
        print(f"  Pik {ev.peak_power_kw:g} kW, sınırı aşan dilim {ev.grid_violations}, "
              f"toplam aşım {ev.grid_excess_kw_slots:g} kW-dilim")
        print(f"  Maliyet {ev.total_cost:.5f} + enerji cezası {ev.energy_penalty:.3f} "
              f"+ güç cezası {ev.grid_penalty:.3f} + zaman cezası {ev.time_penalty:.3f} "
              f"= fitness {ev.fitness:.5f}")


def check_ga(result: GARunResult) -> None:
    """Tek koşuda ilk popülasyonu ve her iyileşmenin gerçekleştiği nesli göster."""
    print(f"\nGA kontrolü (seed {result.seed}) — yalnızca değişim olan nesiller")
    print(" Nesil     Fitness     Maliyet    Geçerli")
    for i in range(len(result.fitness_history)):
        if (i > 0 and result.fitness_history[i] == result.fitness_history[i - 1]
                and result.valid_history[i] == result.valid_history[i - 1]):
            continue
        state = "Evet" if result.valid_history[i] else "Hayır"
        print(f"{i:6} {result.fitness_history[i]:11.5f} {result.cost_history[i]:11.5f} {state:>10}")
    print(f"En iyi planın ilk görüldüğü nesil {result.best_generation}.")
    print(f"Başlangıç dilimleri {result.best_chromosome}")


def metrics(ev: EvaluationResult, elapsed: float, count: int) -> dict:
    """Tüm yöntemler aynı oturum sayısı ve enerji hedefi üzerinden raporlanır."""
    return {
        "Oturum": count,
        "Tamamlanan": ev.completed_sessions,
        "Hedef (kWh)": ev.target_kwh,
        "Aktarılan (kWh)": ev.delivered_kwh,
        "Açık (kWh)": ev.unmet_kwh,
        "Enerji Oranı (%)": ev.energy_fulfillment_ratio * 100,
        "Pik Güç (kW)": ev.peak_power_kw,
        "Güç İhlali": ev.grid_violations,
        "Zaman İhlali": ev.time_violations,
        "Maliyet": ev.total_cost,
        "Fitness": ev.fitness,
        "Geçerli": ev.is_valid,
        "Süre (sn)": elapsed,
    }


def show_baselines(sessions, results) -> list[dict]:
    """Atanamayan oturumları, tek başına süreye sığmayanlardan ayrı gösterir."""
    rows = []
    for result in results:
        ev = result.evaluation
        rows.append({"Yöntem": result.name, **metrics(ev, result.elapsed_seconds, len(sessions))})
        print(f"\n{result.name} — {ev.completed_sessions}/{len(sessions)} oturum tamamlandı, "
              f"açık {ev.unmet_kwh:.3f} kWh, pik {ev.peak_power_kw:g} kW.")
        for i, start in enumerate(result.chromosome):
            if start is None:
                s = sessions[i]
                print(f"  Oturum {i + 1}: {s.kwh_target:.3f} kWh için {s.required_slots} ardışık "
                      f"dilim bulunamadı. Başlangıç aralığı [{s.arrival_slot}, {s.latest_start_slot}].")
    return rows


def cost_saving_percent(reference: EvaluationResult, candidate: EvaluationResult) -> float | None:
    """Aynı grupta yalnızca iki eksiksiz ve geçerli planın maliyetini karşılaştır."""
    if not reference.is_valid or not candidate.is_valid or reference.total_cost <= 0:
        return None
    if reference.completed_sessions != candidate.completed_sessions or reference.target_kwh != candidate.target_kwh:
        return None
    if abs(reference.total_cost - candidate.total_cost) <= EPSILON:
        return 0.0
    return 100 * (reference.total_cost - candidate.total_cost) / reference.total_cost


def main() -> None:
    cfg = ExperimentConfig()
    parser = argparse.ArgumentParser(description="BM469 elektrikli araç şarj planlama deneyi")
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA, help="ACN-Data JSON veya CSV yolu")
    parser.add_argument("--count", type=int, default=cfg.target_session_count, help="Seçilecek oturum sayısı")
    parser.add_argument("--offset", type=int, default=0, help="Atlanacak kronolojik kayıt sayısı")
    parser.add_argument("--output-dir", type=Path, default=PROJECT_ROOT / "outputs", help="Sonuç klasörü")
    checks = parser.add_mutually_exclusive_group()
    checks.add_argument("--check-data", action="store_true", help="Veriyi incele ve GA çalıştırmadan çık")
    checks.add_argument("--check-simulation", action="store_true", help="GA çalıştırmadan kısıt ve ceza hesabını göster")
    checks.add_argument("--check-ga", action="store_true", help="İlk tohumla tek koşunun gelişimini göster")
    checks.add_argument("--check-baselines", action="store_true", help="Yalnızca FCFS ve EDF planlarını denetle")
    args = parser.parse_args()

    try:
        records, raw_count = read_acn_records(args.data)
        feasible, infeasible, sim_origin = prepare_sessions(
            records, args.count, cfg.charger_power_kw, cfg.slot_duration_hours, args.offset
        )
    except (OSError, ValueError) as exc:
        parser.error(f"{exc} Veri yolunu --data ile belirtebilirsiniz.")

    print("\n" + "=" * 72)
    print("VERİ ÖZETİ VE OTURUM BAZINDA ZAMAN KONTROLÜ")
    print("=" * 72)
    selected = len(feasible) + len(infeasible)
    print(f"Veri dosyası                : {args.data}")
    print(f"Ham / temiz kayıt sayısı    : {raw_count} / {len(records)}")
    print(f"Seçilen kronolojik kayıtlar : {args.offset + 1}–{args.offset + selected} ({selected} oturum)")
    print(f"Yerel başlangıç             : {sim_origin} ({sim_origin.tzinfo})")
    print(f"Şarj gücü / dilim süresi    : {cfg.charger_power_kw:g} kW / {60 * cfg.slot_duration_hours:g} dk")
    print(f"Tek başına yetişen oturum   : {len(feasible)}")
    print(f"Yetişemeyen oturum          : {len(infeasible)}")
    for s in infeasible:
        reason = "ilk dilim başlangıcına kadar bekleme" if s.is_physically_feasible else "park süresi yetersiz"
        minutes_needed = s.kwh_target / cfg.charger_power_kw * 60
        minutes_available = (s.departure_position - s.arrival_slot) * cfg.slot_duration_hours * 60
        print(f"  - {s.session_id}: {reason}, gereken {minutes_needed:.2f} dk, kalan {max(0, minutes_available):.2f} dk")
    # Her aracın zamanı bağımsız seçilir. Aynı dilimi birden fazla araç seçebilir.
    plans = 1 if feasible else 0
    energy = 0.0
    for s in feasible:
        plans *= s.latest_start_slot - s.arrival_slot + 1
        energy += s.kwh_target
    print(f"Planlanacak enerji hedefi   : {energy:.3f} kWh")
    plan_count = f"{plans:.3e}" if plans >= 10**12 else str(plans)
    print(f"Şebeke kısıtı öncesi plan   : {plan_count}")
    if args.check_data:
        return
    if not feasible:
        parser.error("Bu aralıkta planlanabilir oturum yok. --offset veya --count değerlerini değiştirin.")

    origin_hour = sim_origin.hour + sim_origin.minute / 60.0
    if args.check_simulation:
        check_simulation(feasible, cfg, origin_hour)
        return
    if not args.check_baselines and not cfg.seeds:
        parser.error("GA için config.py içinde en az bir başlangıç tohumu gerekli.")
    if args.check_ga:
        result = run_genetic_algorithm(feasible, cfg, seed=cfg.seeds[0], origin_hour=origin_hour)
        check_ga(result)
        return

    # Alt sınır planlama kararlarına girdi olmaz. Yalnızca sonuçları doğrular.
    bound = independent_cost_lower_bound(feasible, cfg, origin_hour)
    print(f"Tam hizmet maliyetinin alt sınırı: {bound:.5f} birim")
    fcfs_res = run_fcfs(feasible, cfg, origin_hour)
    edf_res = run_edf(feasible, cfg, origin_hour)

    baselines = (fcfs_res, edf_res)
    rows = show_baselines(feasible, baselines)
    print()
    if args.check_baselines:
        print(pd.DataFrame(rows).round(5).to_string(index=False))
        return

    from src.plots import plot_charging_schedule, plot_power_and_tariff, plot_ga_convergence

    out_dir = args.output_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    # 2. Genetik Algoritma (10 farklı seed)
    ga_runs = []
    for seed in cfg.seeds:
        res = run_genetic_algorithm(feasible, cfg, seed=seed, origin_hour=origin_hour)
        ga_runs.append(res)
        print(f"Seed {seed:3} | En iyi nesil {res.best_generation:3} | "
              f"Maliyet {res.best_eval.total_cost:.5f} | Geçerli {res.best_eval.is_valid}", flush=True)

    best_ga = ga_runs[0]
    run_rows = []
    ga_metrics = []
    for result in ga_runs:
        current = result.best_eval
        if is_better(current, best_ga.best_eval):
            best_ga = result
        values = metrics(current, result.elapsed_seconds, len(feasible))
        ga_metrics.append(values)
        run_rows.append({
            "Seed": result.seed,
            "Başlangıç fitness": result.fitness_history[0],
            "Başlangıç geçerli": result.valid_history[0],
            "En iyi nesil": result.best_generation,
            **values,
        })
    pd.DataFrame(run_rows).round(5).to_csv(out_dir / "ga_runs.csv", index=False, encoding="utf-8-sig")

    ga_label = "En iyi geçerli" if best_ga.best_eval.is_valid else "Geçersiz aday"
    rows.append({
        "Yöntem": f"GA ({ga_label} - Seed {best_ga.seed})",
        **metrics(best_ga.best_eval, best_ga.elapsed_seconds, len(feasible)),
    })
    # Geçerli sütunu, ortalama satırında tüm koşuların geçerliliğini gösterir.
    averages = {"Yöntem": f"GA ({len(ga_runs)} Seed Ortalama)"}
    for key in ga_metrics[0]:
        if key == "Geçerli":
            averages[key] = all(row[key] for row in ga_metrics)
        else:
            averages[key] = statistics.mean(row[key] for row in ga_metrics)
    rows.append(averages)

    print("\nYÖNTEM KARŞILAŞTIRMA TABLOSU")
    summary_df = pd.DataFrame(rows).round(5)
    print(summary_df.to_string(index=False))
    summary_df.to_csv(out_dir / "comparison_summary.csv", index=False, encoding="utf-8-sig")
    if best_ga.best_eval.is_valid and abs(best_ga.best_eval.total_cost - bound) <= EPSILON:
        print("Geçerli GA planı alt sınıra ulaştı. Bu grupta daha düşük maliyet mümkün değil.")
    for reference in baselines:
        saving = cost_saving_percent(reference.evaluation, best_ga.best_eval)
        if saving is None:
            print(f"{reference.name} ile GA için tam hizmet maliyeti karşılaştırılamıyor.")
        else:
            print(f"{reference.name} yöntemine göre en iyi GA maliyet tasarrufu: %{saving:.2f}")

    # Aynı satırdaki başlangıçlar aynı oturuma aittir. Sıfır geçerli bir dilimdir.
    schedules = []
    for i, s in enumerate(feasible):
        schedules.append({
            "Oturum": i + 1,
            "Hedef (kWh)": s.kwh_target,
            "İlk başlangıç": s.arrival_slot,
            "Son başlangıç": s.latest_start_slot,
            "Gereken dilim": s.required_slots,
            "FCFS": fcfs_res.chromosome[i] if fcfs_res.chromosome[i] is not None else "Atanamadı",
            "EDF": edf_res.chromosome[i] if edf_res.chromosome[i] is not None else "Atanamadı",
            f"GA (seed {best_ga.seed})": best_ga.best_chromosome[i],
        })
    pd.DataFrame(schedules).to_csv(out_dir / "session_plans.csv", index=False, encoding="utf-8-sig")

    # En İyi GA Şarj Planını Yazdır
    print("\n" + "=" * 72)
    print(f"GA ŞARJ PLANI — {ga_label} (Seed {best_ga.seed})")
    print("=" * 72)
    for s, start in zip(feasible, best_ga.best_chromosome):
        end = start + s.required_slots - 1 + s.last_slot_fraction
        print(
            f"{s.session_id:<16} | Uygun aralık: [{s.arrival_slot:2d}, {s.departure_position:.3f}) "
            f"| Şarj: [{start:2d}, {end:.3f}) | Hedef: {s.kwh_target:5.2f} kWh "
            f"| Son Dilim: %{s.last_slot_fraction*100:5.1f}"
        )

    # Grafikleri Kaydet
    plot_charging_schedule(feasible, best_ga.best_chromosome, cfg, out_dir / "ga_best_schedule.png",
                           title=f"GA şarj planı — {ga_label} (seed {best_ga.seed})")
    plot_power_and_tariff(best_ga, fcfs_res, edf_res, cfg, origin_hour, out_dir / "power_and_tariff.png")
    plot_ga_convergence(ga_runs, out_dir / "ga_convergence.png")
    print(f"\n[TAMAMLANDI] Tablo ve grafikler '{out_dir}/' klasörüne kaydedildi.")


if __name__ == "__main__":
    main()
