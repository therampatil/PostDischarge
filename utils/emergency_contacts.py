from __future__ import annotations

import csv
import logging
import math
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import httpx


logger = logging.getLogger(__name__)


class EmergencyContactLookup:
    NOMINATIM_SEARCH_URL = "https://nominatim.openstreetmap.org/search"
    CSV_FILE = Path(__file__).resolve().parent.parent / "hospital_directory.csv"
    MAX_HOSPITALS = 3
    USER_AGENT = "post-discharge-agent/1.0 (emergency-contact-lookup)"
    PHONE_FIELDS = (
        "Telephone",
        "Mobile_Number",
        "Emergency_Num",
        "Ambulance_Phone_No",
        "Bloodbank_Phone_No",
        "Tollfree",
        "Helpline",
        "Nodal_Person_Tele",
    )
    ADDRESS_FIELDS = (
        "Location",
        "Address_Original_First_Line",
        "Town",
        "Subtown",
        "Village",
        "Subdistrict",
        "District",
        "State",
        "Pincode",
    )
    STOPWORDS = {
        "india",
        "near",
        "area",
        "road",
        "street",
        "lane",
        "block",
        "sector",
        "city",
        "town",
        "district",
        "state",
        "pin",
        "code",
    }
    PINCODE_WEIGHT = 10
    DISTRICT_WEIGHT = 6
    SUBDISTRICT_WEIGHT = 4
    TOWN_WEIGHT = 4
    STATE_WEIGHT = 3
    TOKEN_WEIGHT = 1

    def __init__(self) -> None:
        self._cache: Dict[str, Dict[str, str]] = {}
        self._hospital_directory: List[Dict[str, Any]] = []
        self._hospital_directory_loaded = False

    async def build_dynamic_variables(self, patient_address: str) -> Dict[str, str]:
        normalized_address = str(patient_address or "").strip()
        cache_key = normalized_address.lower()
        if cache_key in self._cache:
            return dict(self._cache[cache_key])

        ambulance_contacts = "108 (Ambulance); 112 (Emergency Response); 102 (Patient Transport Ambulance)"

        if not normalized_address:
            result = {
                "patient_address": "Address not available",
                "nearby_ambulance_contacts": ambulance_contacts,
                "nearby_hospital_names": "Nearby hospital names unavailable (patient address missing).",
                "nearby_hospitals_contacts": "Nearby hospital numbers unavailable (patient address missing).",
                "emergency_contacts_block": (
                    f"Ambulance: {ambulance_contacts}. "
                    "Nearby hospital numbers unavailable because patient address is missing."
                ),
            }
            self._cache[cache_key] = dict(result)
            return result

        hospitals = await self._lookup_nearby_hospitals(normalized_address)
        if hospitals:
            hospital_names = [item["name"] for item in hospitals if item.get("name")]
            hospital_lines = []
            for item in hospitals:
                if not item.get("name") or not item.get("phone"):
                    continue
                distance = item.get("distance_km")
                if isinstance(distance, (int, float)):
                    distance_text = f"{distance}km"
                else:
                    distance_text = "distance unavailable"
                hospital_lines.append(f"{item['name']} ({distance_text}): {item['phone']}")
            hospital_names_text = "; ".join(hospital_names)
            hospitals_text = "; ".join(hospital_lines)
        else:
            hospital_names_text = "Nearby hospital names not found for this address."
            hospitals_text = "Nearby hospital phone numbers not found for this address."

        emergency_block = (
            f"Patient location: {normalized_address}. "
            f"Ambulance: {ambulance_contacts}. "
            f"Nearby hospitals: {hospitals_text}"
        )
        result = {
            "patient_address": normalized_address,
            "nearby_ambulance_contacts": ambulance_contacts,
            "nearby_hospital_names": hospital_names_text,
            "nearby_hospitals_contacts": hospitals_text,
            "emergency_contacts_block": emergency_block,
        }
        self._cache[cache_key] = dict(result)
        return result

    async def _lookup_nearby_hospitals(self, patient_address: str) -> List[Dict[str, str]]:
        self._ensure_hospital_directory_loaded()
        if not self._hospital_directory:
            return []

        lat_lon = await self._geocode_address(patient_address)
        if lat_lon is not None:
            lat, lon = lat_lon
            by_distance: List[Tuple[float, Dict[str, str]]] = []
            for row in self._get_directory_rows(hospital_only=True):
                row_lat = row.get("lat")
                row_lon = row.get("lon")
                if row_lat is None or row_lon is None:
                    continue
                distance = self._distance_km(lat, lon, row_lat, row_lon)
                by_distance.append(
                    (
                        distance,
                        {
                            "name": row["name"],
                            "phone": row["phone"],
                            "distance_km": round(distance, 1),
                        },
                    )
                )

            if by_distance:
                by_distance.sort(key=lambda row: row[0])
                unique = self._dedupe_hospitals([item for _, item in by_distance])
                if unique:
                    return self._prioritize_phone_entries(unique)[: self.MAX_HOSPITALS]

        text_matches = self._lookup_hospitals_by_text(patient_address)
        if text_matches:
            return text_matches
        return self._fallback_hospitals_without_distance()

    async def _geocode_address(self, patient_address: str) -> Optional[Tuple[float, float]]:
        try:
            params = {
                "q": patient_address,
                "format": "jsonv2",
                "limit": 1,
            }
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.get(
                    self.NOMINATIM_SEARCH_URL,
                    params=params,
                    headers={"User-Agent": self.USER_AGENT},
                )
            response.raise_for_status()
            data = response.json()
            if not isinstance(data, list) or not data:
                return None
            top = data[0]
            lat = float(top.get("lat"))
            lon = float(top.get("lon"))
            return lat, lon
        except Exception as exc:  # noqa: BLE001
            logger.warning("Address geocoding failed for address=%s error=%s", patient_address, exc)
            return None

    def _ensure_hospital_directory_loaded(self) -> None:
        if self._hospital_directory_loaded:
            return
        self._hospital_directory_loaded = True
        csv_path = self.CSV_FILE
        if not csv_path.exists():
            logger.warning("Hospital directory CSV not found at path=%s", csv_path)
            return

        loaded: List[Dict[str, Any]] = []
        try:
            with csv_path.open(newline="", encoding="utf-8") as fh:
                reader = csv.DictReader(fh)
                for row in reader:
                    name = str(row.get("Hospital_Name") or "").strip()
                    if not name:
                        continue
                    lat, lon = self._parse_coordinates(row.get("Location_Coordinates"))
                    phone = self._extract_phone(row)
                    address_parts = [str(row.get(field) or "").strip() for field in self.ADDRESS_FIELDS]
                    address = ", ".join(part for part in address_parts if part and part != "0")
                    searchable = " ".join(
                        str(row.get(field) or "").lower()
                        for field in ("Hospital_Name",) + self.ADDRESS_FIELDS
                    )
                    loaded.append(
                        {
                            "name": name,
                            "phone": phone or "Phone not available",
                            "has_phone": bool(phone),
                            "lat": lat,
                            "lon": lon,
                            "address": address,
                            "searchable": searchable,
                            "is_hospital": self._is_hospital_row(row),
                            "state": str(row.get("State") or "").strip().lower(),
                            "district": str(row.get("District") or "").strip().lower(),
                            "subdistrict": str(row.get("Subdistrict") or "").strip().lower(),
                            "town": str(row.get("Town") or "").strip().lower(),
                            "pincode": str(row.get("Pincode") or "").strip(),
                        }
                    )
        except Exception as exc:  # noqa: BLE001
            logger.warning("Failed to load hospital directory CSV path=%s error=%s", csv_path, exc)
            loaded = []

        self._hospital_directory = loaded
        logger.info("Hospital directory loaded with %d records from %s", len(loaded), csv_path)

    def _lookup_hospitals_by_text(self, patient_address: str) -> List[Dict[str, str]]:
        address = str(patient_address or "").lower()
        tokens = [
            token
            for token in re.findall(r"[a-z0-9]+", address)
            if len(token) >= 3 and token not in self.STOPWORDS
        ]
        if not tokens and not re.search(r"\b\d{6}\b", address):
            return []

        scored: List[Tuple[int, Dict[str, str]]] = []
        address_parts = [part.strip().lower() for part in address.split(",") if part.strip()]
        state_hint = address_parts[-1] if address_parts else ""
        district_hint = address_parts[-2] if len(address_parts) > 1 else ""
        subdistrict_hint = address_parts[-3] if len(address_parts) > 2 else ""
        pincode_match = re.search(r"\b(\d{6})\b", address)
        pincode_hint = pincode_match.group(1) if pincode_match else ""

        for row in self._get_directory_rows(hospital_only=True):
            score = self._score_row_for_address(
                row=row,
                tokens=tokens,
                state_hint=state_hint,
                district_hint=district_hint,
                subdistrict_hint=subdistrict_hint,
                pincode_hint=pincode_hint,
            )
            if score <= 0:
                continue
            if row.get("has_phone"):
                score += 1
            scored.append(
                (
                    score,
                    {
                        "name": row["name"],
                        "phone": row["phone"],
                        "distance_km": "N/A",
                    },
                )
            )
        if not scored:
            return []

        scored.sort(key=lambda item: item[0], reverse=True)
        unique = self._dedupe_hospitals([item for _, item in scored])
        return self._prioritize_phone_entries(unique)[: self.MAX_HOSPITALS]

    def _score_row_for_address(
        self,
        *,
        row: Dict[str, Any],
        tokens: List[str],
        state_hint: str,
        district_hint: str,
        subdistrict_hint: str,
        pincode_hint: str,
    ) -> int:
        score = 0
        searchable = str(row.get("searchable") or "")

        row_state = str(row.get("state") or "")
        row_district = str(row.get("district") or "")
        row_subdistrict = str(row.get("subdistrict") or "")
        row_town = str(row.get("town") or "")
        row_pincode = str(row.get("pincode") or "")

        if pincode_hint and row_pincode == pincode_hint:
            score += self.PINCODE_WEIGHT
        if district_hint and row_district and (district_hint in row_district or row_district in district_hint):
            score += self.DISTRICT_WEIGHT
        if subdistrict_hint and row_subdistrict and (
            subdistrict_hint in row_subdistrict or row_subdistrict in subdistrict_hint
        ):
            score += self.SUBDISTRICT_WEIGHT
        if state_hint and row_state and (state_hint in row_state or row_state in state_hint):
            score += self.STATE_WEIGHT

        if row_town:
            for token in tokens:
                if token in row_town:
                    score += self.TOWN_WEIGHT
                    break

        score += sum(self.TOKEN_WEIGHT for token in tokens if token in searchable)
        return score

    def _fallback_hospitals_without_distance(self) -> List[Dict[str, str]]:
        if not self._hospital_directory:
            return []
        rows = sorted(
            self._get_directory_rows(hospital_only=True),
            key=lambda row: (not bool(row.get("has_phone")), row.get("name", "")),
        )
        items = [
            {
                "name": row["name"],
                "phone": row["phone"],
                "distance_km": "N/A",
            }
            for row in rows
        ]
        return self._dedupe_hospitals(items)[: self.MAX_HOSPITALS]

    @staticmethod
    def _prioritize_phone_entries(items: List[Dict[str, str]]) -> List[Dict[str, str]]:
        with_phone = [item for item in items if str(item.get("phone") or "").lower() != "phone not available"]
        without_phone = [item for item in items if str(item.get("phone") or "").lower() == "phone not available"]
        return with_phone + without_phone

    def _get_directory_rows(self, hospital_only: bool) -> List[Dict[str, Any]]:
        rows = self._hospital_directory
        if not hospital_only:
            return rows

        hospital_rows = [row for row in rows if row.get("is_hospital")]
        if hospital_rows:
            return hospital_rows
        return rows

    @staticmethod
    def _is_hospital_row(row: Dict[str, Any]) -> bool:
        care_type = str(row.get("Hospital_Care_Type") or "").lower()
        category = str(row.get("Hospital_Category") or "").lower()
        name = str(row.get("Hospital_Name") or "").lower()
        return "hospital" in care_type or "hospital" in category or "hospital" in name

    def _dedupe_hospitals(self, items: List[Dict[str, Any]]) -> List[Dict[str, str]]:
        unique: List[Dict[str, str]] = []
        seen = set()
        for item in items:
            key = str(item.get("name") or "").lower()
            if not key or key in seen:
                continue
            seen.add(key)
            unique.append(
                {
                    "name": str(item.get("name") or "").strip(),
                    "phone": str(item.get("phone") or "").strip() or "Phone not available",
                    "distance_km": item.get("distance_km", "N/A"),
                }
            )
            if len(unique) >= self.MAX_HOSPITALS:
                break
        return unique

    def _extract_phone(self, row: Dict[str, Any]) -> str:
        values: List[str] = []
        seen = set()
        for field in self.PHONE_FIELDS:
            normalized = self._normalize_phone(row.get(field))
            if not normalized:
                continue
            for part in re.split(r"[;/,|]+", normalized):
                item = part.strip()
                if not item:
                    continue
                digits_only = re.sub(r"\D", "", item)
                if len(digits_only) < 7:
                    continue
                if item in seen:
                    continue
                seen.add(item)
                values.append(item)
        return ";".join(values)

    @staticmethod
    def _parse_coordinates(raw: Any) -> Tuple[Optional[float], Optional[float]]:
        text = str(raw or "").strip()
        if not text:
            return (None, None)
        match = re.match(r"\s*([-+]?\d+(?:\.\d+)?)\s*,\s*([-+]?\d+(?:\.\d+)?)\s*$", text)
        if not match:
            return (None, None)
        try:
            lat = float(match.group(1))
            lon = float(match.group(2))
            if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                return (None, None)
            return (lat, lon)
        except ValueError:
            return (None, None)

    @staticmethod
    def _normalize_phone(raw: Any) -> str:
        text = str(raw or "").strip()
        if not text:
            return ""
        cleaned = re.sub(r"\s+", " ", text)
        digits = re.sub(r"[^\d+;/,]", "", cleaned)
        if len(re.sub(r"\D", "", digits)) < 7:
            return ""
        return digits

    @staticmethod
    def _distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
        r = 6371.0
        d_lat = math.radians(lat2 - lat1)
        d_lon = math.radians(lon2 - lon1)
        a = (
            math.sin(d_lat / 2) ** 2
            + math.cos(math.radians(lat1))
            * math.cos(math.radians(lat2))
            * math.sin(d_lon / 2) ** 2
        )
        c = 2 * math.atan2(math.sqrt(a), math.sqrt(max(1e-12, 1 - a)))
        return r * c
