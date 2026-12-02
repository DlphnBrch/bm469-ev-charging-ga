from dataclasses import dataclass
from typing import List, Dict, Any
from config import ExperimentConfig, get_tou_tariff
from src.data_loader import ChargingSession


@dataclass
class EvaluationResult:
    fitness: float                 # Minimizasyon hedefi (Maliyet + Cezalar)
    total_cost: float              # Gerçek elektrik maliyeti
    delivered_kwh: float           # Toplam sağlanan enerji
    target_kwh: float              # Toplam hedeflenen enerji
    energy_fulfillment_ratio: float
    peak_power_kw: float           # Simülasyon boyunca görülen en yüksek toplam güç
    grid_violations: int           # Güç sınırının aşıldığı dilim sayısı
    time_violations: int           # Ayrılış zamanını aşan oturum sayısı
    is_valid: bool                 # Hiçbir kısıt ihlali yoksa True
    slot_power_profile: List[float]


def get_valid_start_bounds(session: ChargingSession) -> tuple[int, int]:
    """Bir oturumun kısıt ihlali yapmadan başlayabileceği [en_erken, en_geç] slot aralığı."""
    earliest = session.arrival_slot
    latest = session.departure_slot - session.required_slots
    return earliest, max(earliest, latest)


def repair_chromosome(
    chromosome: List[int],
    sessions: List[ChargingSession],
    cfg: ExperimentConfig,
) -> List[int]:
    """
    Onarım Fonksiyonu (Repair):
    1) Her oturumun başlangıç slotunu kendi [arrival_slot, departure_slot - required_slots]
       penceresinin içine çeker.
    2) Eğer seçilen başlangıç slotu şebeke güç sınırını aşıyorsa, oturumun geçerli penceresi
       içinde toplam güç aşımını en aza indiren en iyi slota kaydırır.
    """
    repaired = list(chromosome)
    n = len(sessions)
    if n == 0:
        return repaired

    horizon = max(s.departure_slot for s in sessions) + 2
    # Önce pencere sınırlarına çek
    for i, s in enumerate(sessions):
        earliest, latest = get_valid_start_bounds(s)
        repaired[i] = max(earliest, min(repaired[i], latest))

    # Şebeke güç aşımını azaltmak için açgözlü yerel düzeltme
    for i, s in enumerate(sessions):
        earliest, latest = get_valid_start_bounds(s)
        if earliest == latest:
            continue

        # i. oturum hariç diğer oturumların slot bazlı güç yükünü hesapla
        other_load = [0.0] * horizon
        for j, other in enumerate(sessions):
            if i == j:
                continue
            st = repaired[j]
            for k in range(other.required_slots):
                slot_idx = st + k
                if 0 <= slot_idx < horizon:
                    frac = other.last_slot_fraction if k == other.required_slots - 1 else 1.0
                    other_load[slot_idx] += cfg.charger_power_kw * frac

        best_slot = repaired[i]
        best_score = (float("inf"), float("inf"))  # (toplam_güç_aşımı, elektrik_maliyeti)

        for candidate_start in range(earliest, latest + 1):
            excess = 0.0
            cost = 0.0
            for k in range(s.required_slots):
                slot_idx = candidate_start + k
                frac = s.last_slot_fraction if k == s.required_slots - 1 else 1.0
                power = cfg.charger_power_kw * frac
                total_p = other_load[slot_idx] + power
                if total_p > cfg.grid_power_limit_kw:
                    excess += total_p - cfg.grid_power_limit_kw
                energy_kwh = power * cfg.slot_duration_hours
                cost += energy_kwh * get_tou_tariff(slot_idx, slot_hours=cfg.slot_duration_hours)

            score = (round(excess, 6), round(cost, 6))
            if score < best_score:
                best_score = score
                best_slot = candidate_start

        repaired[i] = best_slot

    return repaired


def evaluate_chromosome(
    chromosome: List[int],
    sessions: List[ChargingSession],
    cfg: ExperimentConfig,
    origin_hour: float = 0.0,
) -> EvaluationResult:
    """
    Uygunluk (Fitness), Kısıt Kontrolü ve Maliyet Hesabı:
    - Kesintisiz sabit güçle şarj, son dilim kalan enerjiye göre kısaltılır.
    - Ayrılış saatinden sonraya sarkan dilimlerde şarj kesilir (karşılanamayan enerji + zaman cezası).
    - Toplam güç sınırı aşılırsa güç ihlali cezası uygulanır.
    """
    horizon = max(s.departure_slot for s in sessions) + 5
    slot_powers = [0.0] * horizon

    total_cost = 0.0
    delivered_kwh = 0.0
    target_kwh = sum(s.kwh_target for s in sessions)
    time_violations = 0

    for start_slot, s in zip(chromosome, sessions):
        # Geliş zamanından önce başlama durumu varsa
        if start_slot < s.arrival_slot:
            time_violations += (s.arrival_slot - start_slot)

        end_slot = start_slot + s.required_slots
        if end_slot > s.departure_slot:
            time_violations += (end_slot - s.departure_slot)

        for k in range(s.required_slots):
            curr_slot = start_slot + k
            frac = s.last_slot_fraction if k == s.required_slots - 1 else 1.0
            power_kw = cfg.charger_power_kw * frac
            energy_kwh = power_kw * cfg.slot_duration_hours

            # Araç otoparkta olduğu sürece enerji aktarılır
            if s.arrival_slot <= curr_slot < s.departure_slot and 0 <= curr_slot < horizon:
                slot_powers[curr_slot] += power_kw
                delivered_kwh += energy_kwh
                tariff = get_tou_tariff(curr_slot, start_hour_of_day=origin_hour, slot_hours=cfg.slot_duration_hours)
                total_cost += energy_kwh * tariff

    unmet_kwh = max(0.0, target_kwh - delivered_kwh)

    grid_violations = 0
    grid_excess_kw = 0.0
    for p in slot_powers:
        if p > cfg.grid_power_limit_kw + 1e-6:
            grid_violations += 1
            grid_excess_kw += (p - cfg.grid_power_limit_kw)

    peak_power = max(slot_powers) if slot_powers else 0.0
    is_valid = (grid_violations == 0) and (time_violations == 0) and (unmet_kwh <= 1e-4)

    fitness = (
        total_cost
        + cfg.penalty_unmet_energy * unmet_kwh
        + cfg.penalty_grid_excess * grid_excess_kw
        + cfg.penalty_time_window * time_violations
    )

    ratio = (delivered_kwh / target_kwh) if target_kwh > 0 else 1.0

    return EvaluationResult(
        fitness=round(fitness, 4),
        total_cost=round(total_cost, 4),
        delivered_kwh=round(delivered_kwh, 3),
        target_kwh=round(target_kwh, 3),
        energy_fulfillment_ratio=round(ratio, 4),
        peak_power_kw=round(peak_power, 3),
        grid_violations=grid_violations,
        time_violations=time_violations,
        is_valid=is_valid,
        slot_power_profile=slot_powers,
    )