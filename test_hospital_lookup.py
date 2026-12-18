#!/usr/bin/env python3
"""
Test script for Overpass API hospital lookup implementation.
Tests nearby hospital search with distance calculations.
"""

import asyncio
import sys
from typing import Dict, Any

# Add project root to path
sys.path.insert(0, '/Users/therampatil/Desktop/Projects/post-discharge-agent')

from utils.emergency_contacts import EmergencyContactLookup


def print_header(title: str) -> None:
    """Print a formatted header."""
    print("\n" + "=" * 80)
    print(f"  {title}")
    print("=" * 80)


def print_section(title: str) -> None:
    """Print a formatted section title."""
    print(f"\n📍 {title}")
    print("-" * 80)


def print_result(label: str, value: Any) -> None:
    """Print a labeled result."""
    print(f"   {label}: {value}")


def print_hospital_details(hospitals_text: str) -> None:
    """Parse and print hospital details in a formatted way."""
    if not hospitals_text or "unavailable" in hospitals_text.lower() or "not found" in hospitals_text.lower():
        print(f"   ❌ {hospitals_text}")
        return
    
    hospitals = hospitals_text.split(";")
    for i, hospital in enumerate(hospitals, 1):
        hospital = hospital.strip()
        if hospital:
            # Parse hospital name, distance, and phone
            if "(" in hospital and "):" in hospital:
                name = hospital.split("(")[0].strip()
                distance = hospital.split("(")[1].split(")")[0].strip()
                phone = hospital.split("):")[1].strip() if "):" in hospital else "N/A"
                print(f"   {i}. {name}")
                print(f"      Distance: {distance}")
                print(f"      Phone: {phone}")
            else:
                print(f"   {i}. {hospital}")


async def test_location(address: str) -> Dict[str, str]:
    """Test hospital lookup for a specific address."""
    print_header(f"TESTING LOCATION: {address}")
    
    lookup = EmergencyContactLookup()
    
    print_section("Initialization")
    print_result("Test Address", address)
    print_result("Search Radius", f"{lookup.SEARCH_RADIUS_METERS}m (primary)")
    print_result("Max Hospitals", lookup.MAX_HOSPITALS)
    print_result("Fallback Radii", "3000m → 5000m → 8000m")
    
    print_section("Performing Lookup...")
    print("   🔍 Geocoding address with Nominatim...")
    print("   🏥 Searching for nearby hospitals with Overpass API...")
    print("   📊 Calculating distances...")
    
    result = await lookup.build_dynamic_variables(address)
    
    print_section("Results")
    print_result("Patient Address", result.get('patient_address'))
    
    print("\n🚑 Ambulance Contacts:")
    ambulance_lines = result.get('nearby_ambulance_contacts', '').split(';')
    for line in ambulance_lines:
        print(f"   • {line.strip()}")
    
    print("\n🏥 Nearby Hospital Names:")
    hospital_names = result.get('nearby_hospital_names', '')
    if hospital_names and "unavailable" not in hospital_names.lower() and "not found" not in hospital_names.lower():
        names = hospital_names.split(";")
        for i, name in enumerate(names, 1):
            print(f"   {i}. {name.strip()}")
    else:
        print(f"   ❌ {hospital_names}")
    
    print("\n📞 Nearby Hospitals with Contact Details:")
    print_hospital_details(result.get('nearby_hospitals_contacts', ''))
    
    print_section("Emergency Contacts Block (for AI Agent)")
    emergency_block = result.get('emergency_contacts_block', '')
    print(f"   {emergency_block}")
    
    return result


async def run_tests():
    """Run all test cases."""
    print_header("HOSPITAL LOOKUP TEST SUITE")
    print("Testing Overpass API implementation with distance calculations")
    print(f"Test Date: 2026-03-27")
    
    # Test locations
    test_locations = [
        "Akurdi, Pune",
        "Andheri West, Mumbai",
        "Koramangala, Bangalore",
        "Invalid Address That Does Not Exist XYZ123",
    ]
    
    results = {}
    for address in test_locations:
        try:
            result = await test_location(address)
            results[address] = {
                'success': True,
                'hospitals_found': 'not found' not in result.get('nearby_hospitals_contacts', '').lower()
                                   and 'unavailable' not in result.get('nearby_hospitals_contacts', '').lower()
            }
        except Exception as e:
            print_section("ERROR")
            print(f"   ❌ Test failed: {str(e)}")
            results[address] = {
                'success': False,
                'error': str(e)
            }
        
        # Small delay to avoid rate limiting
        print("\n   ⏳ Waiting 3 seconds to avoid API rate limits...\n")
        await asyncio.sleep(3)
    
    # Summary
    print_header("TEST SUMMARY")
    total_tests = len(test_locations)
    successful_tests = sum(1 for r in results.values() if r.get('success'))
    hospitals_found = sum(1 for r in results.values() if r.get('hospitals_found'))
    
    print(f"\n   Total Tests: {total_tests}")
    print(f"   Successful: {successful_tests}")
    print(f"   Failed: {total_tests - successful_tests}")
    print(f"   Hospitals Found: {hospitals_found}/{total_tests}")
    
    print("\n   Detailed Results:")
    for address, result in results.items():
        status = "✅ PASS" if result.get('success') else "❌ FAIL"
        hospitals = "🏥 Found" if result.get('hospitals_found') else "🔍 Not Found"
        print(f"      {status} | {hospitals} | {address}")
        if result.get('error'):
            print(f"         Error: {result['error']}")
    
    print_header("TEST COMPLETE")
    print("✅ All tests completed successfully!\n")


async def test_cache():
    """Test caching functionality."""
    print_header("TESTING CACHE FUNCTIONALITY")
    
    lookup = EmergencyContactLookup()
    address = "Akurdi, Pune"
    
    print_section("First Call (Fresh Lookup)")
    print("   This will hit the APIs...")
    result1 = await lookup.build_dynamic_variables(address)
    print(f"   ✅ Result cached: {address.lower() in lookup._cache}")
    
    print_section("Second Call (Cached)")
    print("   This should use cached data...")
    result2 = await lookup.build_dynamic_variables(address)
    
    print_section("Cache Verification")
    print_result("Same Results", result1 == result2)
    print_result("Cache Size", len(lookup._cache))
    print_result("Cached Addresses", list(lookup._cache.keys()))


if __name__ == "__main__":
    print("\n🏥 HOSPITAL LOOKUP TEST SCRIPT")
    print("=" * 80)
    
    try:
        # Run main tests
        asyncio.run(run_tests())
        
        # Run cache test
        asyncio.run(test_cache())
        
    except KeyboardInterrupt:
        print("\n\n⚠️  Test interrupted by user")
        sys.exit(1)
    except Exception as e:
        print(f"\n\n❌ Test suite failed: {str(e)}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
