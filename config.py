from dataclasses import dataclass, field
from typing import List

@dataclass
class ExperimentConfig:
    # Zaman adımı (saat cinsinden) -> 30 dakika = 0.5 saat
    slot_duration_hours: float = 0.5
    
    # Sabit şarj gücü (kW) ve otopark toplam güç sınırı (kW)
    charger_power_kw: float = 7.0
    grid_power_limit_kw: float = 35.0  # Kısa son dilimler dahil aynı anda en çok 5 araç
    
    # Seçilecek oturum sayısı aralığı
    target_session_count: int = 25
    
    # Cezalar planların sıralamasını etkiler. Geçerlilik ayrıca denetlenir.
    penalty_unmet_energy: float = 100.0   # Karşılanamayan her kWh için ceza
    penalty_grid_excess: float = 150.0    # Güç sınırını aşan her kW-dilim için ceza
    penalty_time_window: float = 200.0    # Erken veya geç başlanan her dilim için ceza
    
    # Genetik Algoritma Parametreleri
    population_size: int = 80
    generations: int = 150
    tournament_size: int = 3
    crossover_rate: float = 0.85
    mutation_rate: float = 0.25
    mutation_max_shift: int = 3           # Zaman kaydırma mutasyonunda max +- slot kayması
    elitism_count: int = 4
    
    # 10 farklı rastgele başlangıç tohumu
    seeds: List[int] = field(default_factory=lambda: [42, 7, 13, 21, 55, 88, 101, 202, 303, 999])


def get_tou_tariff(slot_index: int, start_hour_of_day: float = 0.0, slot_hours: float = 0.5) -> float:
    """
    Varsayımsal Zamana Bağlı Elektrik Tarifesi (TL/kWh veya $/kWh).
    - Gece (00:00 - 06:00): Ucuz (0.12)
    - Gündüz (06:00 - 17:00): Orta (0.22)
    - Puant / Akşam (17:00 - 22:00): Pahalı (0.40)
    - Gece Geç (22:00 - 24:00): Orta (0.22)
    """
    current_hour = (start_hour_of_day + slot_index * slot_hours) % 24.0
    if 0.0 <= current_hour < 6.0:
        return 0.12
    elif 17.0 <= current_hour < 22.0:
        return 0.40
    else:
        return 0.22
