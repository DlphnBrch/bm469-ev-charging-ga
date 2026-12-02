import json
import math
import random
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import List, Tuple
import pandas as pd


@dataclass
class ChargingSession:
    session_id: str
    connection_time: datetime
    disconnect_time: datetime
    kwh_target: float
    arrival_slot: int          # Şarja başlanabilecek ilk geçerli 30 dk slotu
    departure_slot: int        # Ayrılış slotu (bu slottan önce bitmeli: [arrival_slot, departure_slot))
    required_slots: int        # Tam + kısmi gereken toplam dilim sayısı
    last_slot_fraction: float  # Son dilimin doluluk oranı (0 < fraction <= 1.0)
    is_physically_feasible: bool


def load_acn_sessions(
    file_path: str | Path,
    target_count: int = 25,
    charger_power_kw: float = 7.0,
    slot_hours: float = 0.5,
    site_id: str | None = None,
) -> Tuple[List[ChargingSession], List[ChargingSession], datetime]:
    """
    ACN-Data (CSV veya JSON) dosyasını okur, eksik/tutarsız kayıtları eler,
    30 dakikalık slotlara çevirir ve fiziksel olarak yetişemeyenleri ayırır.
    """
    path = Path(file_path)
    if path.suffix.lower() == ".json":
        with open(path, "r", encoding="utf-8") as f:
            raw = json.load(f)
        items = raw["_items"] if isinstance(raw, dict) and "_items" in raw else raw
        df = pd.DataFrame(items)
    else:
        df = pd.read_csv(path)

    if site_id and "siteID" in df.columns:
        df = df[df["siteID"] == site_id].copy()

    # Gerekli alanların kontrolü ve eksik/tutarsız kayıtların elenmesi
    required_cols = ["connectionTime", "disconnectTime", "kWhDelivered"]
    df = df.dropna(subset=required_cols).copy()

    df["connectionTime"] = pd.to_datetime(df["connectionTime"], utc=True, errors="coerce")
    df["disconnectTime"] = pd.to_datetime(df["disconnectTime"], utc=True, errors="coerce")
    df["kWhDelivered"] = pd.to_numeric(df["kWhDelivered"], errors="coerce")
    df = df.dropna(subset=required_cols)

    # Tutarsız kayıtları ele: çıkış <= giriş veya enerji <= 0
    df = df[(df["disconnectTime"] > df["connectionTime"]) & (df["kWhDelivered"] > 0.1)].copy()
    df = df.sort_values("connectionTime").reset_index(drop=True)

    # Tek bir ardışık zaman penceresinden target_count kadar oturum seç
    df_subset = df.iloc[:target_count].copy()

    # Simülasyon başlangıç referans zamanını en erken varışın 30 dk tabanına yuvarla
    min_time = df_subset["connectionTime"].min()
    minute_floor = 0 if min_time.minute < 30 else 30
    sim_origin = min_time.replace(minute=minute_floor, second=0, microsecond=0)

    slot_seconds = slot_hours * 3600.0
    max_energy_per_slot = charger_power_kw * slot_hours

    feasible_sessions: List[ChargingSession] = []
    infeasible_sessions: List[ChargingSession] = []

    for idx, row in df_subset.iterrows():
        sid = str(row.get("sessionID", row.get("_id", f"S_{idx+1:02d}")))
        conn = row["connectionTime"]
        disc = row["disconnectTime"]
        kwh = float(row["kWhDelivered"])

        # Aracın bağlandığı slot (yukarı yuvarlama: bağlandıktan sonraki tam slot başı)
        arrival_slot = math.ceil((conn - sim_origin).total_seconds() / slot_seconds)
        # Aracın ayrıldığı slot (aşağı yuvarlama: ayrılmadan önceki tam slot sonu)
        departure_slot = math.floor((disc - sim_origin).total_seconds() / slot_seconds)

        exact_slots = kwh / max_energy_per_slot
        req_slots = math.ceil(exact_slots)
        last_frac = exact_slots - math.floor(exact_slots)
        if last_frac == 0.0:
            last_frac = 1.0

        available_slots = departure_slot - arrival_slot
        is_feasible = (available_slots >= req_slots) and (req_slots > 0)

        session = ChargingSession(
            session_id=sid,
            connection_time=conn,
            disconnect_time=disc,
            kwh_target=round(kwh, 3),
            arrival_slot=arrival_slot,
            departure_slot=departure_slot,
            required_slots=req_slots,
            last_slot_fraction=round(last_frac, 4),
            is_physically_feasible=is_feasible,
        )

        if is_feasible:
            feasible_sessions.append(session)
        else:
            infeasible_sessions.append(session)

    return feasible_sessions, infeasible_sessions, sim_origin


def generate_sample_acn_csv(output_path: str | Path, num_rows: int = 35, seed: int = 42) -> Path:
    """
    ACN-Data indirilmeden önce kodu doğrudan test etmek için
    gerçekçi ACN-Data şemasında örnek CSV üretir.
    """
    rng = random.Random(seed)
    base = datetime(2021, 9, 15, 7, 0, 0)
    rows = []

    for i in range(num_rows):
        arr_offset_min = rng.randint(0, 600)  # 07:00 - 17:00 arası gelişler
        conn = base + timedelta(minutes=arr_offset_min)
        park_hours = rng.uniform(2.5, 9.5)
        disc = conn + timedelta(hours=park_hours)
        # Bazı araçlar bilerek yetişmeyecek kadar yüksek kWh alsın ki eleme raporu görünsün
        kwh = rng.uniform(5.0, 32.0) if i % 8 != 0 else rng.uniform(45.0, 55.0)
        rows.append({
            "sessionID": f"ACN_CALTECH_{i+1:03d}",
            "siteID": "caltech",
            "connectionTime": conn.isoformat() + "Z",
            "disconnectTime": disc.isoformat() + "Z",
            "kWhDelivered": round(kwh, 2),
        })

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(out, index=False)
    return out