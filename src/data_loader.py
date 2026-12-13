import json
import math
import random
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import List, Tuple
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import pandas as pd


@dataclass
class ChargingSession:
    session_id: str
    connection_time: datetime
    disconnect_time: datetime
    kwh_target: float
    arrival_slot: int          # Bağlandıktan sonraki ilk dilim başlangıcı
    departure_slot: int        # Son park diliminden sonraki indeks (hariç)
    required_slots: int        # Tam + kısmi gereken toplam dilim sayısı
    last_slot_fraction: float  # Son dilimin doluluk oranı (0 < fraction <= 1.0)
    is_physically_feasible: bool  # Bağlanır bağlanmaz başlarsa yetişiyor mu?
    last_available_fraction: float = 1.0  # Son park diliminde araç ne kadar kalıyor?

    @property
    def latest_start_slot(self) -> int:
        """Son şarj parçası çıkıştan önce bitmiyorsa bir dilim erken başla."""
        latest = self.departure_slot - self.required_slots
        if self.last_slot_fraction > self.last_available_fraction + 1e-10:
            latest -= 1
        return latest

    @property
    def departure_position(self) -> float:
        """Dilim cinsinden kesirli, gerçek ayrılış anı."""
        return self.departure_slot - 1 + self.last_available_fraction


def read_acn_records(file_path: str | Path, site_id: str | None = None) -> tuple[pd.DataFrame, int]:
    """Kronolojik, temiz kayıtları ve dosyadaki ham kayıt sayısını döndürür."""
    path = Path(file_path)
    if not path.is_file():
        raise FileNotFoundError(f"ACN-Data dosyası bulunamadı: {path}")
    if path.suffix.lower() == ".json":
        with path.open(encoding="utf-8-sig") as f:
            raw = json.load(f)
        items = raw.get("_items") if isinstance(raw, dict) else raw
        if not isinstance(items, list) or not items:
            raise ValueError("JSON içinde boş olmayan bir oturum listesi bekleniyor (_items).")
        if any(not isinstance(item, dict) for item in items):
            raise ValueError("Her oturum bir JSON nesnesi olmalı.")
        df = pd.DataFrame(items)
    elif path.suffix.lower() == ".csv":
        df = pd.read_csv(path, dtype={"siteID": str, "sessionID": str})
    else:
        raise ValueError("Desteklenen veri biçimleri JSON ve CSV.")

    raw_count = len(df)
    if site_id and "siteID" in df.columns:
        df = df[df["siteID"].astype(str) == site_id].copy()

    required_cols = ["connectionTime", "disconnectTime", "kWhDelivered"]
    missing = [col for col in required_cols if col not in df.columns]
    if missing:
        raise ValueError(f"Eksik veri alanları: {', '.join(missing)}")
    for col in ("connectionTime", "disconnectTime"):
        df[col] = pd.to_datetime(df[col], format="mixed", utc=True, errors="coerce")
    df["kWhDelivered"] = pd.to_numeric(df["kWhDelivered"], errors="coerce")
    df = df.dropna(subset=required_cols)
    df = df[(df["disconnectTime"] > df["connectionTime"])
            & (df["kWhDelivered"] > 0) & (df["kWhDelivered"] < math.inf)].copy()
    if df.empty:
        raise ValueError("Temizleme ve tesis filtresinden sonra geçerli oturum kalmadı.")
    df = df.sort_values("connectionTime", kind="stable")
    if "sessionID" in df:
        duplicates = df["sessionID"].notna() & df["sessionID"].duplicated()
        df = df.loc[~duplicates].copy()

    # Kaynak saatleri UTC olarak oku, tarife için tesisin yerel saatine dönüştür.
    zones = df["timezone"].dropna().unique() if "timezone" in df else []
    if len(zones) > 1:
        raise ValueError("Bir deneyde tek bir tesis saat dilimi kullanılmalı.")
    zone = str(zones[0]) if len(zones) else "UTC"
    try:
        local_zone = ZoneInfo(zone)
    except ZoneInfoNotFoundError as exc:
        raise ValueError(f"Saat dilimi tanınmadı: {zone}. tzdata kurulumunu kontrol edin.") from exc
    for col in ("connectionTime", "disconnectTime"):
        df[col] = df[col].dt.tz_convert(local_zone)
    return df.reset_index(drop=True), raw_count


def prepare_sessions(
    records: pd.DataFrame,
    target_count: int = 25,
    charger_power_kw: float = 7.0,
    slot_hours: float = 0.5,
    offset: int = 0,
) -> Tuple[List[ChargingSession], List[ChargingSession], datetime]:
    """Ardışık oturumları seçer ve her birini şebeke sınırından bağımsız sınar."""
    if offset < 0 or target_count <= 0 or offset >= len(records):
        raise ValueError("Kayıt başlangıcı dosya içinde, oturum sayısı pozitif olmalı.")
    if not (0 < charger_power_kw < math.inf and 0 < slot_hours < math.inf):
        raise ValueError("Şarj gücü ve dilim süresi sonlu ve pozitif olmalı.")

    df_subset = records.iloc[offset:offset + target_count]
    slot_duration = timedelta(hours=slot_hours)
    sim_origin = df_subset.iloc[0]["connectionTime"].floor(slot_duration)
    max_energy_per_slot = charger_power_kw * slot_hours

    feasible_sessions: List[ChargingSession] = []
    infeasible_sessions: List[ChargingSession] = []

    for idx, row in df_subset.iterrows():
        sid = row.get("sessionID")
        if pd.isna(sid):
            sid = row.get("_id")
        sid = str(sid) if pd.notna(sid) else f"S_{idx+1:02d}"
        conn = row["connectionTime"]
        disc = row["disconnectTime"]
        kwh = float(row["kWhDelivered"])

        # Başlangıçlar dilim sınırında, bitiş ise dilim içinde olabilir.
        arrival_slot = math.ceil((conn - sim_origin) / slot_duration)
        departure_position = (disc - sim_origin) / slot_duration
        departure_slot = math.ceil(departure_position)
        exact_slots = kwh / max_energy_per_slot
        req_slots = math.ceil(exact_slots)
        park_hours = (disc - conn).total_seconds() / 3600

        session = ChargingSession(
            session_id=sid,
            connection_time=conn,
            disconnect_time=disc,
            kwh_target=kwh,
            arrival_slot=arrival_slot,
            departure_slot=departure_slot,
            required_slots=req_slots,
            last_slot_fraction=exact_slots - (req_slots - 1),
            is_physically_feasible=park_hours * charger_power_kw + 1e-10 >= kwh,
            last_available_fraction=departure_position - (departure_slot - 1),
        )

        if session.arrival_slot <= session.latest_start_slot:
            feasible_sessions.append(session)
        else:
            infeasible_sessions.append(session)

    return feasible_sessions, infeasible_sessions, sim_origin


def load_acn_sessions(
    file_path: str | Path,
    target_count: int = 25,
    charger_power_kw: float = 7.0,
    slot_hours: float = 0.5,
    site_id: str | None = None,
    offset: int = 0,
) -> Tuple[List[ChargingSession], List[ChargingSession], datetime]:
    """Dosya okuma ve oturum seçimini tek çağrıyla yapar."""
    records, _ = read_acn_records(file_path, site_id)
    return prepare_sessions(records, target_count, charger_power_kw, slot_hours, offset)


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
