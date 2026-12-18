import pytest

from utils.emergency_contacts import EmergencyContactLookup


@pytest.mark.asyncio
async def test_build_dynamic_variables_without_address_uses_fallback() -> None:
    lookup = EmergencyContactLookup()
    result = await lookup.build_dynamic_variables("")

    assert result["patient_address"] == "Address not available"
    assert "108" in result["nearby_ambulance_contacts"]
    assert "112" in result["nearby_ambulance_contacts"]
    assert "unavailable" in result["nearby_hospital_names"].lower()
    assert "unavailable" in result["nearby_hospitals_contacts"].lower()


@pytest.mark.asyncio
async def test_build_dynamic_variables_with_hospitals_formats_contacts(monkeypatch: pytest.MonkeyPatch) -> None:
    lookup = EmergencyContactLookup()

    async def fake_lookup(_address: str):
        return [
            {"name": "City Care Hospital", "phone": "+912233445566", "distance_km": 1.5},
            {"name": "Metro General", "phone": "+912266778899", "distance_km": 2.3},
        ]

    monkeypatch.setattr(lookup, "_lookup_nearby_hospitals", fake_lookup)

    result = await lookup.build_dynamic_variables("Pune, Maharashtra")

    assert result["patient_address"] == "Pune, Maharashtra"
    assert "City Care Hospital" in result["nearby_hospital_names"]
    assert "City Care Hospital" in result["nearby_hospitals_contacts"]
    assert "+912233445566" in result["nearby_hospitals_contacts"]
    assert "Metro General" in result["emergency_contacts_block"]
    assert "108" in result["emergency_contacts_block"]


def test_normalize_phone_filters_invalid_values() -> None:
    assert EmergencyContactLookup._normalize_phone(None) == ""
    assert EmergencyContactLookup._normalize_phone("abc") == ""
    assert EmergencyContactLookup._normalize_phone("+91 22 3344 5566") == "+912233445566"
