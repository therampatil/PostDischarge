#!/usr/bin/env python3
"""
Test OpenStreetMap hospital data coverage for various Indian locations.
Shows which areas have good hospital data with phone numbers.
"""

import asyncio
import sys
from datetime import datetime

sys.path.insert(0, '/Users/therampatil/Desktop/Projects/post-discharge-agent')

from utils.emergency_contacts import EmergencyContactLookup


async def test_location(lookup, location):
    """Test a single location and return results."""
    try:
        result = await lookup.build_dynamic_variables(location)
        hospitals_text = result['nearby_hospitals_contacts']
        
        has_hospitals = (
            'not found' not in hospitals_text.lower() 
            and 'unavailable' not in hospitals_text.lower()
        )
        
        if has_hospitals:
            count = len(hospitals_text.split(';'))
            return {
                'location': location,
                'status': '✅ HAS DATA',
                'count': count,
                'hospitals': hospitals_text
            }
        else:
            return {
                'location': location,
                'status': '❌ NO DATA',
                'count': 0,
                'hospitals': hospitals_text
            }
    except Exception as e:
        return {
            'location': location,
            'status': '⚠️  ERROR',
            'count': 0,
            'error': str(e)
        }


async def main():
    """Test multiple locations across India."""
    print("\n" + "=" * 90)
    print("  🏥 HOSPITAL DATA COVERAGE TEST - OPENSTREETMAP")
    print("=" * 90)
    print(f"Test Date: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print()
    
    # Comprehensive list of Indian locations
    locations = [
        # Pune & Surrounding Areas
        "Pune, Maharashtra",
        "Shivaji Nagar, Pune",
        "Koregaon Park, Pune",
        "Kothrud, Pune",
        "Hinjewadi, Pune",
        "Viman Nagar, Pune",
        "Aundh, Pune",
        "Baner, Pune",
        "Wakad, Pune",
        "Pimpri-Chinchwad, Pune",
        "Akurdi, Pune",
        "Kharadi, Pune",
        
        # Mumbai & Surrounding
        "Mumbai, Maharashtra",
        "Andheri West, Mumbai",
        "Andheri East, Mumbai",
        "Bandra, Mumbai",
        "Dadar, Mumbai",
        "Thane, Maharashtra",
        "Navi Mumbai, Maharashtra",
        
        # Bangalore
        "Bangalore, Karnataka",
        "Koramangala, Bangalore",
        "Indiranagar, Bangalore",
        "Whitefield, Bangalore",
        "HSR Layout, Bangalore",
        
        # Delhi NCR
        "Delhi",
        "Connaught Place, Delhi",
        "Dwarka, Delhi",
        "Noida, Uttar Pradesh",
        "Gurgaon, Haryana",
        
        # Other Major Cities
        "Chennai, Tamil Nadu",
        "Hyderabad, Telangana",
        "Kolkata, West Bengal",
        "Ahmedabad, Gujarat",
        "Jaipur, Rajasthan",
        "Lucknow, Uttar Pradesh",
    ]
    
    lookup = EmergencyContactLookup()
    results = []
    
    print("Testing locations (this will take a few minutes)...\n")
    
    for i, location in enumerate(locations, 1):
        print(f"[{i}/{len(locations)}] Testing: {location:<40}", end=" ", flush=True)
        result = await test_location(lookup, location)
        results.append(result)
        print(f"{result['status']}")
        
        # Rate limit protection - wait between requests
        if i < len(locations):
            await asyncio.sleep(2)
    
    # Analyze results
    print("\n" + "=" * 90)
    print("  📊 RESULTS SUMMARY")
    print("=" * 90)
    
    with_data = [r for r in results if r['status'] == '✅ HAS DATA']
    no_data = [r for r in results if r['status'] == '❌ NO DATA']
    errors = [r for r in results if r['status'] == '⚠️  ERROR']
    
    print(f"\nTotal Locations Tested: {len(results)}")
    print(f"✅ With Hospital Data: {len(with_data)} ({len(with_data)*100//len(results)}%)")
    print(f"❌ No Hospital Data: {len(no_data)} ({len(no_data)*100//len(results)}%)")
    print(f"⚠️  Errors: {len(errors)} ({len(errors)*100//len(results)}%)")
    
    # Show locations WITH data
    if with_data:
        print("\n" + "=" * 90)
        print("  ✅ LOCATIONS WITH HOSPITAL DATA (RECOMMENDED)")
        print("=" * 90)
        
        # Group by city
        pune_locs = [r for r in with_data if 'pune' in r['location'].lower()]
        mumbai_locs = [r for r in with_data if 'mumbai' in r['location'].lower() or 'thane' in r['location'].lower() or 'navi' in r['location'].lower()]
        bangalore_locs = [r for r in with_data if 'bangalore' in r['location'].lower() or 'bengaluru' in r['location'].lower()]
        delhi_locs = [r for r in with_data if 'delhi' in r['location'].lower() or 'noida' in r['location'].lower() or 'gurgaon' in r['location'].lower()]
        other_locs = [r for r in with_data if r not in pune_locs + mumbai_locs + bangalore_locs + delhi_locs]
        
        if pune_locs:
            print("\n📍 PUNE & SURROUNDING:")
            for r in sorted(pune_locs, key=lambda x: x['count'], reverse=True):
                print(f"   ✅ {r['location']:<40} ({r['count']} hospitals)")
        
        if mumbai_locs:
            print("\n📍 MUMBAI & SURROUNDING:")
            for r in sorted(mumbai_locs, key=lambda x: x['count'], reverse=True):
                print(f"   ✅ {r['location']:<40} ({r['count']} hospitals)")
        
        if bangalore_locs:
            print("\n📍 BANGALORE:")
            for r in sorted(bangalore_locs, key=lambda x: x['count'], reverse=True):
                print(f"   ✅ {r['location']:<40} ({r['count']} hospitals)")
        
        if delhi_locs:
            print("\n📍 DELHI NCR:")
            for r in sorted(delhi_locs, key=lambda x: x['count'], reverse=True):
                print(f"   ✅ {r['location']:<40} ({r['count']} hospitals)")
        
        if other_locs:
            print("\n📍 OTHER CITIES:")
            for r in sorted(other_locs, key=lambda x: x['count'], reverse=True):
                print(f"   ✅ {r['location']:<40} ({r['count']} hospitals)")
    
    # Show locations WITHOUT data
    if no_data:
        print("\n" + "=" * 90)
        print("  ❌ LOCATIONS WITHOUT HOSPITAL DATA")
        print("=" * 90)
        for r in no_data:
            print(f"   ❌ {r['location']}")
    
    # Show sample hospital details
    if with_data:
        print("\n" + "=" * 90)
        print("  📋 SAMPLE HOSPITAL DETAILS (Top 3 Locations)")
        print("=" * 90)
        
        top_3 = sorted(with_data, key=lambda x: x['count'], reverse=True)[:3]
        for r in top_3:
            print(f"\n📍 {r['location']} ({r['count']} hospitals):")
            print("   " + "-" * 86)
            hospitals = r['hospitals'].split(';')
            for i, hosp in enumerate(hospitals[:3], 1):
                hosp = hosp.strip()
                if '(' in hosp and '):' in hosp:
                    name = hosp.split('(')[0].strip()
                    distance = hosp.split('(')[1].split(')')[0]
                    phone = hosp.split('):')[1].strip()
                    print(f"   {i}. {name}")
                    print(f"      📏 Distance: {distance}")
                    print(f"      ☎️  Phone: {phone}")
                else:
                    print(f"   {i}. {hosp}")
    
    print("\n" + "=" * 90)
    print("  💡 RECOMMENDATIONS")
    print("=" * 90)
    
    if with_data:
        best_pune = [r for r in pune_locs if r['count'] >= 2] if pune_locs else []
        best_mumbai = [r for r in mumbai_locs if r['count'] >= 2] if mumbai_locs else []
        best_bangalore = [r for r in bangalore_locs if r['count'] >= 2] if bangalore_locs else []
        
        print("\n✅ BEST LOCATIONS TO USE:")
        if best_pune:
            print(f"\n   Pune Patients:")
            for r in best_pune[:3]:
                print(f"      • {r['location']}")
        
        if best_mumbai:
            print(f"\n   Mumbai Patients:")
            for r in best_mumbai[:3]:
                print(f"      • {r['location']}")
        
        if best_bangalore:
            print(f"\n   Bangalore Patients:")
            for r in best_bangalore[:3]:
                print(f"      • {r['location']}")
    
    print("\n⚠️  FOR LOCATIONS WITHOUT DATA:")
    print("   • System will fall back to ambulance numbers (108, 112, 102)")
    print("   • Always sufficient for emergency situations")
    print("   • Try using broader area names (e.g., 'Pune' instead of specific locality)")
    
    print("\n" + "=" * 90)
    print("  ✅ TEST COMPLETE")
    print("=" * 90)
    print()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n\n⚠️  Test interrupted by user")
        sys.exit(1)
    except Exception as e:
        print(f"\n\n❌ Test failed: {str(e)}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
