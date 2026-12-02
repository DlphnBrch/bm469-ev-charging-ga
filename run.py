from pathlib import Path
import statistics
import pandas as pd
from config import ExperimentConfig
from src.data_loader import generate_sample_acn_csv, load_acn_sessions
from src.ga import run_genetic_algorithm
from src.baselines import run_fcfs, run_edf
from src.plots import plot_charging_schedule, plot_power_and_tariff, plot_ga_convergence


def main() -> None:
    cfg = ExperimentConfig()
    raw_file = Path("data/raw/acn_sessions.csv")
    out_dir = Path("outputs")
    out_dir.mkdir(parents=True, exist_ok=True)

    # Eğer henüz ACN-Data dosyası indirilmediyse örnek ACN formatında veri üret
    if not raw_file.exists():
        print(f"[BİLGİ] {raw_file} bulunamadı, test için örnek ACN-Data CSV oluşturuluyor...")
        generate_sample_acn_csv(raw_file, num_rows=32, seed=42)

    feasible, infeasible, sim_origin = load_acn_sessions(
        file_path=raw_file,
        target_count=cfg.target_session_count,
        charger_power_kw=cfg.charger_power_kw,
        slot_hours=cfg.slot_duration_hours,
    )

    origin_hour = sim_origin.hour + sim_origin.minute / 60.0

    print("\n" + "=" * 72)
    print("VERİ ÖZETİ VE FİZİBİLİTE KONTROLÜ")
    print("=" * 72)
    print(f"Simülasyon Başlangıç Zamanı : {sim_origin}")
    print(f"Geçerli Oturum Sayısı       : {len(feasible)}")
    print(f"Yetişemeyen Oturum Sayısı   : {len(infeasible)}")
    if infeasible:
        print("\n[UYARI] Seçilen sabit güçle ayrılıştan önce enerji hedefini karşılayamayan oturumlar:")
        for s in infeasible:
            avail_slots = s.departure_slot - s.arrival_slot
            print(f"  - {s.session_id}: Hedef={s.kwh_target} kWh, Gereken={s.required_slots} slot, Mevcut={avail_slots} slot")

    # 1. Baz Yöntemler: FCFS ve EDF
    fcfs_res = run_fcfs(feasible, cfg, origin_hour)
    edf_res = run_edf(feasible, cfg, origin_hour)

    # 2. Genetik Algoritma (10 farklı seed)
    ga_runs = []
    for seed in cfg.seeds:
        res = run_genetic_algorithm(feasible, cfg, seed=seed, origin_hour=origin_hour)
        ga_runs.append(res)

    best_ga = min(ga_runs, key=lambda r: r.best_eval.fitness)

    # Terminalde Karşılaştırma Tablosu
    print("\n" + "=" * 72)
    print("YÖNTEM KARŞILAŞTIRMA TABLOSU")
    print("=" * 72)

    rows = [
        {
            "Yöntem": "FCFS",
            "Maliyet": fcfs_res.evaluation.total_cost,
            "Enerji Oranı (%)": round(fcfs_res.evaluation.energy_fulfillment_ratio * 100, 2),
            "Pik Güç (kW)": fcfs_res.evaluation.peak_power_kw,
            "Güç İhlali": fcfs_res.evaluation.grid_violations,
            "Zaman İhlali": fcfs_res.evaluation.time_violations,
            "Geçerli": fcfs_res.evaluation.is_valid,
            "Süre (sn)": fcfs_res.elapsed_seconds,
        },
        {
            "Yöntem": "EDF",
            "Maliyet": edf_res.evaluation.total_cost,
            "Enerji Oranı (%)": round(edf_res.evaluation.energy_fulfillment_ratio * 100, 2),
            "Pik Güç (kW)": edf_res.evaluation.peak_power_kw,
            "Güç İhlali": edf_res.evaluation.grid_violations,
            "Zaman İhlali": edf_res.evaluation.time_violations,
            "Geçerli": edf_res.evaluation.is_valid,
            "Süre (sn)": edf_res.elapsed_seconds,
        },
        {
            "Yöntem": f"GA (En İyi - Seed {best_ga.seed})",
            "Maliyet": best_ga.best_eval.total_cost,
            "Enerji Oranı (%)": round(best_ga.best_eval.energy_fulfillment_ratio * 100, 2),
            "Pik Güç (kW)": best_ga.best_eval.peak_power_kw,
            "Güç İhlali": best_ga.best_eval.grid_violations,
            "Zaman İhlali": best_ga.best_eval.time_violations,
            "Geçerli": best_ga.best_eval.is_valid,
            "Süre (sn)": best_ga.elapsed_seconds,
        },
        {
            "Yöntem": "GA (10 Seed Ortalama)",
            "Maliyet": round(statistics.mean(r.best_eval.total_cost for r in ga_runs), 4),
            "Enerji Oranı (%)": round(statistics.mean(r.best_eval.energy_fulfillment_ratio * 100 for r in ga_runs), 2),
            "Pik Güç (kW)": round(statistics.mean(r.best_eval.peak_power_kw for r in ga_runs), 3),
            "Güç İhlali": round(statistics.mean(r.best_eval.grid_violations for r in ga_runs), 2),
            "Zaman İhlali": round(statistics.mean(r.best_eval.time_violations for r in ga_runs), 2),
            "Geçerli": all(r.best_eval.is_valid for r in ga_runs),
            "Süre (sn)": round(statistics.mean(r.elapsed_seconds for r in ga_runs), 4),
        },
    ]

    summary_df = pd.DataFrame(rows)
    print(summary_df.to_string(index=False))
    summary_df.to_csv(out_dir / "comparison_summary.csv", index=False)

    # En İyi GA Şarj Planını Yazdır
    print("\n" + "=" * 72)
    print(f"EN İYİ GA ŞARJ PLANI DETAYI (Seed {best_ga.seed})")
    print("=" * 72)
    for s, start in zip(feasible, best_ga.best_chromosome):
        end = start + s.required_slots
        print(
            f"{s.session_id:<16} | Park: [{s.arrival_slot:2d}, {s.departure_slot:2d}) "
            f"| Şarj: [{start:2d}, {end:2d}) | Hedef: {s.kwh_target:5.2f} kWh "
            f"| Son Dilim: %{s.last_slot_fraction*100:5.1f}"
        )

    # Grafikleri Kaydet
    plot_charging_schedule(feasible, best_ga.best_chromosome, cfg, out_dir / "ga_best_schedule.png")
    plot_power_and_tariff(best_ga, fcfs_res, edf_res, cfg, origin_hour, out_dir / "power_and_tariff.png")
    plot_ga_convergence(ga_runs, out_dir / "ga_convergence.png")
    print(f"\n[TAMAMLANDI] Tablo ve grafikler '{out_dir}/' klasörüne kaydedildi.")


if __name__ == "__main__":
    main()