#!/usr/bin/env python3
"""
Focused test for Akurdi, Pune location only.
Tests the new hospital lookup implementation with detailed output.
"""

import asyncio
import json
import sys

import httpx

sys.path.insert(0, '/Users/therampatil/Desktop/Projects/post-discharge-agent')

from utils.emergency_contacts import EmergencyContactLookup


async def diagnose_lookup_failure(lookup: EmergencyContactLookup, address: str) -> dict:
    diagnostics = {
        "address": address,
        "geocode_ok": False,
        "geocode_error": "",
        "lat": None,
        "lon": None,
        "overpass_ok": False,
        "overpass_endpoint_used": "",
        "overpass_endpoints_tried": [],
        "overpass_error": "",
        "overpass_status_code": None,
        "radius_attempts_m": [],
        "radius_used_m": None,
        "elements_found": 0,
        "hospitals_with_phone": 0,
        "reason": "",
    }

    # Step 1: geocode address with explicit diagnostics.
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            geocode_resp = await client.get(
                lookup.NOMINATIM_SEARCH_URL,
                params={"q": address, "format": "jsonv2", "limit": 1},
                headers={"User-Agent": lookup.USER_AGENT},
            )
        geocode_resp.raise_for_status()
        geocode_data = geocode_resp.json()
        if not isinstance(geocode_data, list) or not geocode_data:
            diagnostics["reason"] = "GEOCODE_NO_MATCH"
            return diagnostics
        top = geocode_data[0]
        lat = float(top.get("lat"))
        lon = float(top.get("lon"))
        diagnostics["lat"] = lat
        diagnostics["lon"] = lon
        diagnostics["geocode_ok"] = True
    except Exception as exc:  # noqa: BLE001
        diagnostics["geocode_error"] = str(exc)
        diagnostics["reason"] = "GEOCODE_FAILED"
        return diagnostics

    # Step 2: run Overpass query with explicit diagnostics.
    radii = [lookup.SEARCH_RADIUS_METERS, 5000, 8000]
    last_mirror_errors = []
    for radius in radii:
        diagnostics["radius_attempts_m"].append(radius)
        query = (
            f"[out:json][timeout:15];"
            f"("
            f'node["amenity"="hospital"](around:{radius},{diagnostics["lat"]},{diagnostics["lon"]});'
            f'way["amenity"="hospital"](around:{radius},{diagnostics["lat"]},{diagnostics["lon"]});'
            f'relation["amenity"="hospital"](around:{radius},{diagnostics["lat"]},{diagnostics["lon"]});'
            f");"
            f"out center tags {lookup.MAX_HOSPITALS * 6};"
        )

        payload = None
        mirror_errors = []
        for endpoint in lookup.OVERPASS_URLS:
            diagnostics["overpass_endpoints_tried"].append(endpoint)
            try:
                async with httpx.AsyncClient(timeout=20.0) as client:
                    overpass_resp = await client.post(
                        endpoint,
                        data={"data": query},
                        headers={"User-Agent": lookup.USER_AGENT},
                    )
                diagnostics["overpass_status_code"] = overpass_resp.status_code
                overpass_resp.raise_for_status()
                diagnostics["overpass_ok"] = True
                diagnostics["overpass_endpoint_used"] = endpoint
                diagnostics["radius_used_m"] = radius
                payload = overpass_resp.json()
                break
            except httpx.HTTPStatusError as exc:
                mirror_errors.append(f"{endpoint} -> HTTP {exc.response.status_code}")
                diagnostics["overpass_status_code"] = exc.response.status_code
                if exc.response.status_code == 429:
                    diagnostics["reason"] = "OVERPASS_RATE_LIMIT_429"
                elif exc.response.status_code == 504:
                    diagnostics["reason"] = "OVERPASS_TIMEOUT_504"
                else:
                    diagnostics["reason"] = f"OVERPASS_HTTP_{exc.response.status_code}"
            except Exception as exc:  # noqa: BLE001
                mirror_errors.append(f"{endpoint} -> {type(exc).__name__}: {exc!r}")
                diagnostics["reason"] = "OVERPASS_REQUEST_FAILED"

        if payload is None:
            last_mirror_errors = mirror_errors
            continue

        # Inspect elements and phone availability for this radius.
        elements = payload.get("elements", []) if isinstance(payload, dict) else []
        diagnostics["elements_found"] = len(elements)
        if not elements:
            diagnostics["reason"] = "NO_HOSPITAL_ELEMENTS_IN_RADIUS"
            continue

        with_phone = 0
        for el in elements:
            if not isinstance(el, dict):
                continue
            tags = el.get("tags") if isinstance(el.get("tags"), dict) else {}
            phone_raw = (
                tags.get("phone")
                or tags.get("contact:phone")
                or tags.get("contact:mobile")
                or tags.get("mobile")
            )
            if lookup._normalize_phone(phone_raw):
                with_phone += 1
        diagnostics["hospitals_with_phone"] = with_phone

        if with_phone == 0:
            diagnostics["reason"] = "HOSPITALS_FOUND_BUT_NO_PHONE_TAGS"
            continue

        diagnostics["reason"] = "LOOKUP_SHOULD_HAVE_RESULTS"
        return diagnostics

    diagnostics["overpass_error"] = " | ".join(last_mirror_errors)
    return diagnostics


async def main():
    print("\n" + "=" * 80)
    print("  🏥 HOSPITAL LOOKUP TEST - SHIVAJINAGAR, PUNE")
    print("=" * 80)
    
    lookup = EmergencyContactLookup()
    address = "Shivajinagar, Pune"
    
    print(f"\n📍 Test Location: {address}")
    print(f"🔍 Search Strategy:")
    print(f"   • Search radius: {lookup.SEARCH_RADIUS_METERS}m")
    print(f"   • Max hospitals to return: {lookup.MAX_HOSPITALS}")
    
    print("\n⏳ Performing lookup (this may take 10-15 seconds)...")
    print("   Step 1: Geocoding 'Shivajinagar, Pune' via Nominatim...")
    print("   Step 2: Searching for hospitals via Overpass API...")
    print("   Step 3: Calculating distances and sorting by proximity...")
    
    try:
        result = await lookup.build_dynamic_variables(address)
        
        print("\n" + "=" * 80)
        print("  ✅ RESULTS")
        print("=" * 80)
        
        print(f"\n📌 Patient Address:")
        print(f"   {result['patient_address']}")
        
        print(f"\n🚑 Ambulance Numbers (always available):")
        for line in result['nearby_ambulance_contacts'].split(';'):
            print(f"   • {line.strip()}")
        
        print(f"\n🏥 Nearby Hospital Names:")
        hospital_names = result['nearby_hospital_names']
        lookup_failed = "not found" in hospital_names.lower() or "unavailable" in hospital_names.lower()
        if "not found" in hospital_names.lower() or "unavailable" in hospital_names.lower():
            print(f"   ⚠️  {hospital_names}")
            print(f"   Running diagnostics to identify root cause...")
            diagnostics = await diagnose_lookup_failure(lookup, address)
            print(f"   Root cause code: {diagnostics['reason']}")

            if diagnostics["reason"] == "GEOCODE_NO_MATCH":
                print("   Reason: Address could not be matched by Nominatim geocoder.")
            elif diagnostics["reason"] == "GEOCODE_FAILED":
                print(f"   Reason: Geocoding request failed: {diagnostics['geocode_error']}")
            elif diagnostics["reason"] == "OVERPASS_RATE_LIMIT_429":
                print("   Reason: Overpass API rate limit reached (HTTP 429).")
            elif diagnostics["reason"] == "OVERPASS_TIMEOUT_504":
                print("   Reason: Overpass API gateway timeout (HTTP 504).")
            elif diagnostics["reason"].startswith("OVERPASS_HTTP_"):
                print(f"   Reason: Overpass API HTTP error {diagnostics['overpass_status_code']}.")
            elif diagnostics["reason"] == "OVERPASS_REQUEST_FAILED":
                print(f"   Reason: Overpass request failed: {diagnostics['overpass_error']}")
            elif diagnostics["reason"] == "NO_HOSPITAL_ELEMENTS_IN_RADIUS":
                print(
                    "   Reason: No hospital elements returned even after radius fallback (3km -> 5km -> 8km)."
                )
            elif diagnostics["reason"] == "HOSPITALS_FOUND_BUT_NO_PHONE_TAGS":
                print(
                    f"   Reason: {diagnostics['elements_found']} hospital entries found, "
                    "but none had usable phone tags in OpenStreetMap."
                )
            else:
                print("   Reason: Unknown fallback condition.")

            if diagnostics.get("overpass_endpoints_tried"):
                print("   Overpass mirrors tried:")
                for endpoint in diagnostics["overpass_endpoints_tried"]:
                    marker = " (used)" if endpoint == diagnostics.get("overpass_endpoint_used") else ""
                    print(f"      - {endpoint}{marker}")
            if diagnostics.get("radius_attempts_m"):
                attempts = ", ".join(str(v) for v in diagnostics["radius_attempts_m"])
                print(f"   Radius attempts (m): {attempts}")
            if diagnostics.get("radius_used_m"):
                print(f"   Radius used for final response: {diagnostics['radius_used_m']}m")

            print("   Diagnostics snapshot:")
            print("   " + json.dumps(diagnostics, ensure_ascii=False))
        else:
            for i, name in enumerate(hospital_names.split(';'), 1):
                print(f"   {i}. {name.strip()}")
        
        print(f"\n📞 Nearby Hospitals with Distance & Phone:")
        hospitals_contacts = result['nearby_hospitals_contacts']
        if "not found" in hospitals_contacts.lower() or "unavailable" in hospitals_contacts.lower():
            print(f"   ⚠️  {hospitals_contacts}")
        else:
            for i, hospital in enumerate(hospitals_contacts.split(';'), 1):
                hospital = hospital.strip()
                if '(' in hospital and '):' in hospital:
                    name = hospital.split('(')[0].strip()
                    distance = hospital.split('(')[1].split(')')[0]
                    phone = hospital.split('):')[1].strip()
                    print(f"\n   {i}. {name}")
                    print(f"      📏 Distance: {distance}")
                    print(f"      ☎️  Phone: {phone}")
                else:
                    print(f"   {i}. {hospital}")
        
        print(f"\n💬 Emergency Contacts Block (used by AI during call):")
        print(f"   {result['emergency_contacts_block']}")
        
        print("\n" + "=" * 80)
        print("  ✅ TEST COMPLETE")
        print("=" * 80)
        
        # Recommendations
        print("\n💡 Recommendations:")
        if "not found" in hospitals_contacts.lower():
            print("   • Shivajinagar area may have limited hospital phone-tag data in OpenStreetMap")
            print("   • Try a more specific address: 'Shivajinagar Bus Stand, Pune'")
            print("   • Or include landmark/locality for better geocoding precision")
            print("   • Fallback: System always provides ambulance numbers (108, 112, 102)")
            if lookup_failed:
                print("   • Check 'Root cause code' above to know exactly which step failed")
        else:
            print("   ✅ System is working correctly!")
            print("   ✅ Hospital names and phone numbers are available for voice sharing")
        
    except Exception as e:
        print(f"\n❌ Error: {str(e)}")
        import traceback
        traceback.print_exc()
        return 1
    
    return 0


if __name__ == "__main__":
    try:
        exit_code = asyncio.run(main())
        sys.exit(exit_code)
    except KeyboardInterrupt:
        print("\n\n⚠️  Test interrupted")
        sys.exit(1)
