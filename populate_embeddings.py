import asyncio
from prisma import Prisma
import os
from google import genai
import traceback

# Configure Gemini
# Using the same configuration as test_complex_queries.py
client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))

async def get_embedding(text: str):
    try:
        resp = client.models.embed_content(
            model="gemini-embedding-001",
            contents=[text]
        )
        return resp.embeddings[0]
    except Exception as e:
        print(f"Error generating embedding: {e}")
        # Return zero vector as fallback
        return [0.0] * 1536

async def ensure_reference_data(db: Prisma):
    print("Ensuring reference data exists...")
    
    # Country
    await db.execute_raw('''
        INSERT INTO "Country" (id, name, image, description)
        VALUES ('country-1', 'India', 'india.jpg', 'India')
        ON CONFLICT (id) DO NOTHING
    ''')
    
    # State
    await db.execute_raw('''
        INSERT INTO "State" (id, name, slug, "countryId", image, description)
        VALUES ('state-1', 'Maharashtra', 'maharashtra', 'country-1', 'mh.jpg', 'Maharashtra')
        ON CONFLICT (id) DO NOTHING
    ''')
    
    # City
    await db.execute_raw('''
        INSERT INTO "City" (id, name, slug, "stateId", image, description)
        VALUES ('city-mumbai', 'Mumbai', 'mumbai', 'state-1', 'mumbai.jpg', 'Mumbai')
        ON CONFLICT (id) DO NOTHING
    ''')
    
    # Localities
    await db.execute_raw('''
        INSERT INTO "Locality" (id, name, slug, "cityId", image, description)
        VALUES 
        ('locality-bandra', 'Bandra West', 'bandra-west', 'city-mumbai', 'bandra.jpg', 'Queen of Suburbs'),
        ('locality-andheri', 'Andheri West', 'andheri-west', 'city-mumbai', 'andheri.jpg', 'Suburban Hub')
        ON CONFLICT (id) DO NOTHING
    ''')
    
    # SubLocalities
    await db.execute_raw('''
        INSERT INTO "SubLocality" (id, name, slug, "localityId", image, description)
        VALUES 
        ('subloc-pali', 'Pali Hill', 'pali-hill', 'locality-bandra', 'pali.jpg', 'Exclusive residential area'),
        ('subloc-lokhandwala', 'Lokhandwala', 'lokhandwala', 'locality-andheri', 'lokhandwala.jpg', 'Popular residential and commercial hub')
        ON CONFLICT (id) DO NOTHING
    ''')
    print("Reference data checked/inserted.")

async def populate_data():
    db = Prisma()
    await db.connect()
    
    try:
        await ensure_reference_data(db)
        
        # Projects Data
        projects = [
            {
                "id": "proj-bandra-heights",
                "name": "Bandra Heights",
                "locality": "locality-bandra",
                "subloc": "subloc-pali",
                "desc": "Luxury residential project in Pali Hill, Bandra West. Features sea-view apartments, rooftop infinity pool, state-of-the-art gym, and concierge services. Close to Carter Road promenade.",
                "summary": "Premium sea-view apartments in Pali Hill",
                "address": "Plot 45, Pali Hill, Bandra West, Mumbai",
                "landmark": "Near Gold's Gym",
                "lat": "19.0600",
                "long": "72.8200"
            },
            {
                "id": "proj-andheri-complex",
                "name": "Andheri Lifestyle City",
                "locality": "locality-andheri",
                "subloc": "subloc-lokhandwala",
                "desc": "Large township in Lokhandwala, Andheri West with 2, 3, and 4 BHK apartments. Amenities include clubhouse, jogging track, children's play area, and shopping complex within premises. Excellent connectivity to Metro.",
                "summary": "Modern township with world-class amenities in Andheri",
                "address": "Lokhandwala Back Road, Andheri West, Mumbai",
                "landmark": "Near Infinity Mall",
                "lat": "19.1300",
                "long": "72.8100"
            },
            {
                "id": "proj-sea-breeze",
                "name": "Sea Breeze Residences",
                "locality": "locality-bandra",
                "subloc": "subloc-pali",
                "desc": "Boutique apartments facing the sea in Bandra West. Exclusive 4 BHK residences with private elevators and decks. High-end specifications and italian marble flooring.",
                "summary": "Exclusive sea-facing 4 BHK residences",
                "address": "Carter Road, Bandra West, Mumbai",
                "landmark": "Opposite Cafe Coffee Day",
                "lat": "19.0700",
                "long": "72.8250"
            }
        ]
        
        print(f"\nProcessing {len(projects)} projects...")
        
        # Delete existing test projects to ensure clean state
        print("Cleaning up old test data...")
        project_ids = [p['id'] for p in projects]
        # Format for SQL IN clause
        ids_str = "'" + "','".join(project_ids) + "'"
        await db.execute_raw(f'DELETE FROM "Project" WHERE id IN ({ids_str})')
        print("Cleanup complete.")
        
        for p in projects:
            print(f"  Processing Project: {p['name']}...")
            embedding = await get_embedding(p['desc'])
            embedding_str = f"[{','.join(map(str, embedding))}]"
            
            # Insert Project
            try:
                print(f"   Inserting project {p['id']}...")
                await db.execute_raw(
                    '''
                    INSERT INTO "Project" (
                        id, "projectName", "projectType", "projectCategory", 
                        "projectSummary", slug, "slugId", status, "countryId", 
                        "stateId", "cityId", "localityId", "subLocalityId", 
                        embedding
                    )
                    VALUES (
                        $1, $2, 'RESIDENTIAL', 'COMPLEX', $3, $4, $5, 
                        'READY_TO_MOVE', 'country-1', 'state-1', 'city-mumbai', 
                        $6, $7, $8::vector
                    )
                    ON CONFLICT (id) DO UPDATE SET
                        embedding = $8::vector,
                        "projectSummary" = $3
                    ''',
                    p['id'], p['name'], p['summary'], p['id'], p['id'],
                    p['locality'], p['subloc'], embedding_str
                )
                print(f"   ✓ Project {p['id']} inserted/updated.")
            except Exception as e:
                print(f"   ❌ Error inserting project {p['id']}: {e}")
            
            # Insert Address
            try:
                await db.execute_raw(
                    '''
                    INSERT INTO "ProjectAddress" (
                        id, "projectId", "fullAddress", landmark, pincode, 
                        latitude, longitude
                    )
                    VALUES ($1, $2, $3, $4, '400000', $5, $6)
                    ON CONFLICT ("projectId") DO UPDATE SET
                        "fullAddress" = $3,
                        landmark = $4
                    ''',
                    f"addr-{p['id']}", p['id'], p['address'], p['landmark'],
                    p['lat'], p['long']
                )
            except Exception as e:
                print(f"   ❌ Error inserting address for {p['id']}: {e}")
            
        # Properties Data
        properties = [
            {
                "id": "prop-bh-3bhk-1",
                "projectId": "proj-bandra-heights",
                "name": "3BHK Luxury Flat",
                "desc": "Spacious 3BHK in Bandra Heights with sea view. 1800 sqft carpet, servant room, 2 car parks. Higher floor.",
                "price": 65000000,
                "bhk": 3,
                "bathrooms": 4,
                "area": 1800,
                "furnishing": "SEMI_FURNISHED"
            },
            {
                "id": "prop-bh-4bhk-1",
                "projectId": "proj-bandra-heights",
                "name": "4BHK Penthouse",
                "desc": "Lavish 4BHK Penthouse in Bandra Heights with private terrace. Panoramic views of the city and sea. Fully furnished with italian furniture.",
                "price": 120000000,
                "bhk": 4,
                "bathrooms": 5,
                "area": 3200,
                "furnishing": "FURNISHED"
            },
            {
                "id": "prop-alc-2bhk-1",
                "projectId": "proj-andheri-complex",
                "name": "Cozy 2BHK Apartment",
                "desc": "Well-designed 2BHK in Andheri Lifestyle City. Garden facing, modular kitchen, video door phone. Perfect for small families.",
                "price": 22500000,
                "bhk": 2,
                "bathrooms": 2,
                "area": 950,
                "furnishing": "UNFURNISHED"
            },
            {
                "id": "prop-alc-3bhk-1",
                "projectId": "proj-andheri-complex",
                "name": "Premium 3BHK",
                "desc": "3BHK with balcony in Andheri Lifestyle City. Pool view, cross ventilation, 2 covered car parks. Ready to move in.",
                "price": 35000000,
                "bhk": 3,
                "bathrooms": 3,
                "area": 1350,
                "furnishing": "SEMI_FURNISHED"
            },
            {
                "id": "prop-sb-4bhk-1",
                "projectId": "proj-sea-breeze",
                "name": "Sea Facing 4BHK",
                "desc": "Ultra-luxury 4BHK in Sea Breeze Residences. Uninterrupted sea view, floor to ceiling windows, home automation. The ultimate address in Bandra.",
                "price": 150000000,
                "bhk": 4,
                "bathrooms": 5,
                "area": 2800,
                "furnishing": "FURNISHED"
            }
        ]
        
        print(f"\nProcessing {len(properties)} properties...")
        
        for prop in properties:
            print(f"  Processing Property: {prop['name']}...")
            embedding = await get_embedding(prop['desc'])
            embedding_str = f"[{','.join(map(str, embedding))}]"
            
            # Insert Property
            await db.execute_raw(
                '''
                INSERT INTO "Property" (
                    id, slug, approved, "projectId", embedding
                )
                VALUES ($1, $2, true, $3, $4::vector)
                ON CONFLICT (id) DO UPDATE SET
                    embedding = $4::vector
                ''',
                prop['id'], prop['id'], prop['projectId'], embedding_str
            )
            
            # Basic Details
            await db.execute_raw(
                '''
                INSERT INTO "PropertyBasicDetails" (
                    id, "propertyId", name, email, "propertyUse", 
                    "listingType", "propertyCategory", "contactNumber"
                )
                VALUES ($1, $2, 'Owner Name', 'owner@example.com', 'Residential', 'Sell', 'Apartment_Flat', '9999999999')
                ON CONFLICT (id) DO NOTHING
                ''',
                f"basic-{prop['id']}", prop['id']
            )
            
            # Details
            await db.execute_raw(
                '''
                INSERT INTO "PropertyDetails" (
                    id, "propertyId", "ownershipType", "carpetArea", 
                    "areaType", configuration, bathrooms, balconies, 
                    "furnishingType", "carParking", "bikeParking", 
                    "totalFloors", "floorNo", availability
                )
                VALUES ($1, $2, 'Freehold', $3, 'Carpet', $4, $5, 2, $6, True, True, 20, 10, 'ReadyToMove')
                ON CONFLICT (id) DO UPDATE SET
                    "carpetArea" = $3,
                    configuration = $4,
                    bathrooms = $5,
                    "furnishingType" = $6
                ''',
                f"details-{prop['id']}", prop['id'], float(prop['area']), 
                float(prop['bhk']), prop['bathrooms'], prop['furnishing']
            )
            
            # Pricing
            await db.execute_raw(
                '''
                INSERT INTO "Pricing" (
                    id, "propertyId", "expectedPrice", "isNegotiable", 
                    "maintenanceCost"
                )
                VALUES ($1, $2, $3, True, 5000)
                ON CONFLICT ("propertyId") DO UPDATE SET
                    "expectedPrice" = $3
                ''',
                f"price-{prop['id']}", prop['id'], float(prop['price'])
            )
            
            # Location
            await db.execute_raw(
                '''
                INSERT INTO "PropertyLocationDetails" (
                    id, "propertyId", address, "zoneType"
                )
                VALUES ($1, $2, 'Mumbai', 'Residential')
                ON CONFLICT (id) DO NOTHING
                ''',
                f"loc-{prop['id']}", prop['id']
            )

        print("\nDatabase population complete!")

    except Exception as e:
        print(f"\n❌ Error: {e}")
        traceback.print_exc()
    finally:
        await db.disconnect()

if __name__ == "__main__":
    asyncio.run(populate_data())
