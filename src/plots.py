from pathlib import Path
from typing import List
import matplotlib.pyplot as plt
from config import ExperimentConfig, get_tou_tariff
from src.data_loader import ChargingSession
from src.ga import GARunResult
from src.baselines import BaselineResult


def plot_charging_schedule(
    sessions: List[ChargingSession],
    chromosome: List[int],
    cfg: ExperimentConfig,
    output_path: str | Path,
    title: str = "En İyi GA Şarj Planı (Zaman Dilimleri)",
) -> None:
    """Her aracın park penceresini (açık gri) ve aktif şarj dilimlerini (renkli bar) çizer."""
    fig, ax = plt.subplots(figsize=(13, max(6, len(sessions) * 0.35)))

    for idx, (s, start) in enumerate(zip(sessions, chromosome)):
        # Park penceresi (arka plan)
        park_duration = s.departure_slot - s.arrival_slot
        ax.barh(idx, park_duration, left=s.arrival_slot, height=0.6, color="#E0E0E0", edgecolor="#BDBDBD", label="Park Penceresi" if idx == 0 else "")

        # Aktif şarj dilimleri (son dilim kısaltması dahil)
        exact_duration = (s.required_slots - 1) + s.last_slot_fraction
        ax.barh(idx, exact_duration, left=start, height=0.45, color="#1976D2", label="Aktif Şarj" if idx == 0 else "")

    ax.set_yticks(range(len(sessions)))
    ax.set_yticklabels([s.session_id for s in sessions], fontsize=8)
    ax.invert_yaxis()
    ax.set_xlabel("Zaman Dilimi (30 Dakikalık Slot İndeksi)")
    ax.set_title(title)
    ax.grid(axis="x", linestyle="--", alpha=0.5)
    ax.legend(loc="upper right")
    plt.tight_layout()
    plt.savefig(output_path, dpi=200)
    plt.close(fig)


def plot_power_and_tariff(
    ga_best: GARunResult,
    fcfs: BaselineResult,
    edf: BaselineResult,
    cfg: ExperimentConfig,
    origin_hour: float,
    output_path: str | Path,
) -> None:
    """Toplam şebeke güç profili, güç sınırı ve zamana bağlı tarifeyi karşılaştırır."""
    max_len = max(
        len(ga_best.best_eval.slot_power_profile),
        len(fcfs.evaluation.slot_power_profile),
        len(edf.evaluation.slot_power_profile),
    )
    slots = list(range(max_len))

    def pad(arr: List[float]) -> List[float]:
        return arr + [0.0] * (max_len - len(arr))

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(13, 8), sharex=True, gridspec_kw={"height_ratios": [3, 1]})

    ax1.step(slots, pad(fcfs.evaluation.slot_power_profile), where="post", label="FCFS Güç (kW)", linestyle="--", alpha=0.8)
    ax1.step(slots, pad(edf.evaluation.slot_power_profile), where="post", label="EDF Güç (kW)", linestyle="-.", alpha=0.8)
    ax1.step(slots, pad(ga_best.best_eval.slot_power_profile), where="post", label="GA En İyi Güç (kW)", linewidth=2.2, color="#2E7D32")
    ax1.axhline(cfg.grid_power_limit_kw, color="#D32F2F", linestyle=":", linewidth=2, label=f"Şebeke Güç Sınırı ({cfg.grid_power_limit_kw} kW)")

    ax1.set_ylabel("Toplam Güç (kW)")
    ax1.set_title("Yöntemlere Göre Toplam Şarj Gücü Profili ve Şebeke Sınırı")
    ax1.grid(True, linestyle="--", alpha=0.4)
    ax1.legend(loc="upper right")

    tariffs = [get_tou_tariff(s, start_hour_of_day=origin_hour, slot_hours=cfg.slot_duration_hours) for s in slots]
    ax2.bar(slots, tariffs, width=0.9, color="#FFA000", alpha=0.75, label="Birim Tarife")
    ax2.set_ylabel("Tarife")
    ax2.set_xlabel("Zaman Dilimi (30 Dakikalık Slot İndeksi)")
    ax2.grid(True, linestyle="--", alpha=0.4)

    plt.tight_layout()
    plt.savefig(output_path, dpi=200)
    plt.close(fig)


def plot_ga_convergence(ga_runs: List[GARunResult], output_path: str | Path) -> None:
    """10 farklı seed için GA yakınsama eğrilerini çizer."""
    fig, ax = plt.subplots(figsize=(10, 5))
    for run in ga_runs:
        ax.plot(run.fitness_history, alpha=0.65, label=f"Seed {run.seed}")
    ax.set_xlabel("Nesil (Generation)")
    ax.set_ylabel("En İyi Uygunluk Değeri (Maliyet + Ceza)")
    ax.set_title("10 Farklı Başlangıç Tohumu (Seed) İçin GA Yakınsama Eğrileri")
    ax.grid(True, linestyle="--", alpha=0.4)
    ax.legend(ncol=2, fontsize=8)
    plt.tight_layout()
    plt.savefig(output_path, dpi=200)
    plt.close(fig)