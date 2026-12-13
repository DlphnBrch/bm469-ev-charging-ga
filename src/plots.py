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
        park_duration = (s.disconnect_time - s.connection_time).total_seconds() / (3600 * cfg.slot_duration_hours)
        park_start = s.departure_position - park_duration
        ax.barh(idx, park_duration, left=park_start, height=0.6, color="#E0E0E0", edgecolor="#BDBDBD", label="Park Penceresi" if idx == 0 else "")

        # Aktif şarj dilimleri (son dilim kısaltması dahil)
        exact_duration = (s.required_slots - 1) + s.last_slot_fraction
        ax.barh(idx, exact_duration, left=start, height=0.45, color="#1976D2", label="Aktif Şarj" if idx == 0 else "")

    ax.set_yticks(range(len(sessions)))
    ax.set_yticklabels([s.session_id for s in sessions], fontsize=8)
    ax.invert_yaxis()
    ax.set_xlabel(f"Zaman dilimi ({cfg.slot_duration_hours * 60:g} dakika)")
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
    """Her dilimin pik gücünü, güç sınırını ve o dilimdeki tarifeyi gösterir."""
    max_len = max(
        len(ga_best.best_eval.slot_power_profile),
        len(fcfs.evaluation.slot_power_profile),
        len(edf.evaluation.slot_power_profile),
    )
    slots = list(range(max_len))

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(13, 8), sharex=True, gridspec_kw={"height_ratios": [3, 1]})

    for name, ev, style, color in (
        ("FCFS", fcfs.evaluation, "--", "#1976D2"),
        ("EDF", edf.evaluation, "-.", "#9C27B0"),
        ("GA", ga_best.best_eval, "-", "#2E7D32"),
    ):
        label = f"{name} ({ev.completed_sessions}/{len(ga_best.best_chromosome)} oturum)"
        if ev.grid_violations or ev.time_violations:
            label += " — sınır ihlali"
        elif not ev.is_valid:
            label += " — eksik enerji"
        ax1.stairs(ev.slot_power_profile, label=label, linestyle=style, color=color, linewidth=2)
    ax1.axhline(cfg.grid_power_limit_kw, color="#D32F2F", linestyle=":", linewidth=2, label=f"Şebeke Güç Sınırı ({cfg.grid_power_limit_kw} kW)")

    ax1.set_ylabel("Dilim içi en yüksek güç (kW)")
    ax1.set_title("Şarj planlarının pik güçleri ve şebeke sınırı")
    ax1.set_xlim(0, max_len)
    ax1.grid(True, linestyle="--", alpha=0.4)
    ax1.legend(loc="upper right")

    tariffs = [get_tou_tariff(s, start_hour_of_day=origin_hour, slot_hours=cfg.slot_duration_hours) for s in slots]
    ax2.bar(slots, tariffs, align="edge", width=1, color="#FFA000", alpha=0.75, label="Birim Tarife")
    ax2.set_ylabel("Tarife")
    ax2.set_xlabel(f"Zaman dilimi ({cfg.slot_duration_hours * 60:g} dakika)")
    ax2.grid(True, linestyle="--", alpha=0.4)

    plt.tight_layout()
    plt.savefig(output_path, dpi=200)
    plt.close(fig)


def plot_ga_convergence(ga_runs: List[GARunResult], output_path: str | Path) -> None:
    """Başlangıç popülasyonunu 0. nesil olarak gösterir."""
    fig, ax = plt.subplots(figsize=(10, 5))
    for run in ga_runs:
        ax.step(range(len(run.fitness_history)), run.fitness_history, where="post",
                alpha=0.75, label=f"Seed {run.seed}")
    ax.set_xlabel("Nesil (0 = başlangıç popülasyonu)")
    ax.set_ylabel("En İyi Uygunluk Değeri (Maliyet + Ceza)")
    ax.set_title(f"Genetik algoritmanın {len(ga_runs)} koşudaki yakınsama eğrileri")
    ax.grid(True, linestyle="--", alpha=0.4)
    ax.legend(ncol=2, fontsize=8)
    plt.tight_layout()
    plt.savefig(output_path, dpi=200)
    plt.close(fig)
