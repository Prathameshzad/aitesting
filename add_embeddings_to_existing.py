import asyncio
from prisma import Prisma
import os
from google import genai
import traceback

# Configure Gemini
# Ensure you are using the correct model name. 
# 'text-embedding-004' is recommended for dimension flexibility, 
# but 'gemini-embedding-001' works with slicing too.
client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))

async def get_embedding(text: str):
    try:
        # Request the embedding
        resp = client.models.embed_content(
            model="gemini-embedding-001",
            contents=[text]
        )
        
        # FIX 1: Extract the actual list of floats using .values
        embedding_values = resp.embeddings[0].values
        
        # FIX 2: Handle Dimension Mismatch (1536 vs 3072 vs 768)
        # Your DB expects 1536. 
        # If model gives 3072 (Gemini default), we slice it (MRL compatible).
        # If model gives 768, we pad it.
        target_dim = 1536
        current_dim = len(embedding_values)
        
        if current_dim > target_dim:
            # Truncate to 1536
            return embedding_values[:target_dim]
        elif current_dim < target_dim:
            # Pad with zeros to 1536
            return embedding_values + [0.0] * (target_dim - current_dim)
            
        return embedding_values

    except Exception as e:
        print(f"Error generating embedding API call: {e}")
        return None

async def add_embeddings_to_projects():
    db = Prisma()
    await db.connect()
    
    try:
        # Fetch all projects without embeddings
        print("Fetching existing projects...")
        projects = await db.query_raw('''
            SELECT id, "projectName", "projectSummary", embedding IS NULL as needs_embedding
            FROM "Project"
        ''')
        
        print(f"Found {len(projects)} total projects")
        
        # Filter projects that need embeddings
        projects_needing_embeddings = [p for p in projects if p.get('needs_embedding')]
        print(f"{len(projects_needing_embeddings)} projects need embeddings")
        
        if len(projects_needing_embeddings) == 0:
            print("All projects already have embeddings!")
            return
        
        # Process each project
        success_count = 0
        error_count = 0
        
        for i, project in enumerate(projects_needing_embeddings, 1):
            project_id = project['id']
            project_name = project.get('projectName', 'Unnamed Project')
            project_summary = project.get('projectSummary', '')
            
            print(f"\n[{i}/{len(projects_needing_embeddings)}] Processing: {project_name}")
            
            # Create text for embedding
            text_for_embedding = project_summary if project_summary else project_name
            
            if not text_for_embedding:
                print(f"  ⚠️  Skipping - no text available for embedding")
                error_count += 1
                continue
            
            # Generate embedding
            print(f"  Generating embedding...")
            embedding = await get_embedding(text_for_embedding)
            
            if embedding is None:
                print(f"  ❌ Failed to generate embedding (API Error)")
                error_count += 1
                continue
            
            # Format embedding for PostgreSQL
            # This works because 'embedding' is now a clean list of floats
            embedding_str = f"[{','.join(map(str, embedding))}]"
            
            # Update project with embedding
            try:
                await db.execute_raw(
                    '''
                    UPDATE "Project"
                    SET embedding = $1::vector
                    WHERE id = $2
                    ''',
                    embedding_str,
                    project_id
                )
                print(f"  ✓ Successfully added embedding")
                success_count += 1
            except Exception as e:
                print(f"  ❌ Error updating project DB: {e}")
                error_count += 1
        
        print(f"\n{'='*60}")
        print(f"SUMMARY - PROJECTS")
        print(f"{'='*60}")
        print(f"Total processed: {len(projects_needing_embeddings)}")
        print(f"✓ Successful: {success_count}")
        print(f"❌ Errors: {error_count}")
        print(f"{'='*60}")
        
    except Exception as e:
        print(f"\n❌ Project Error: {e}")
        traceback.print_exc()
    finally:
        await db.disconnect()

async def add_embeddings_to_properties():
    db = Prisma()
    await db.connect()
    
    try:
        # Fetch all properties without embeddings
        print("\nFetching existing properties...")
        properties = await db.query_raw('''
            SELECT 
                prop.id,
                prop.slug,
                pb."propertyCategory",
                pd.configuration as bhk,
                pd."carpetArea",
                pd."furnishingType",
                pl.address,
                prop.embedding IS NULL as needs_embedding
            FROM "Property" prop
            LEFT JOIN "PropertyBasicDetails" pb ON prop.id = pb."propertyId"
            LEFT JOIN "PropertyDetails" pd ON prop.id = pd."propertyId"
            LEFT JOIN "PropertyLocationDetails" pl ON prop.id = pl."propertyId"
        ''')
        
        print(f"Found {len(properties)} total properties")
        
        # Filter properties that need embeddings
        properties_needing_embeddings = [p for p in properties if p.get('needs_embedding')]
        print(f"{len(properties_needing_embeddings)} properties need embeddings")
        
        if len(properties_needing_embeddings) == 0:
            print("All properties already have embeddings!")
            return
        
        # Process each property
        success_count = 0
        error_count = 0
        
        for i, prop in enumerate(properties_needing_embeddings, 1):
            prop_id = prop['id']
            slug = prop.get('slug', 'unknown')
            
            print(f"\n[{i}/{len(properties_needing_embeddings)}] Processing: {slug}")
            
            # Create descriptive text for embedding
            text_parts = []
            
            if prop.get('propertyCategory'):
                text_parts.append(str(prop['propertyCategory']))
            
            if prop.get('bhk'):
                text_parts.append(f"{prop['bhk']} BHK")
            
            if prop.get('carpetArea'):
                text_parts.append(f"{prop['carpetArea']} sqft")
            
            if prop.get('furnishingType'):
                text_parts.append(str(prop['furnishingType']))
            
            if prop.get('address'):
                text_parts.append(f"in {prop['address']}")
            
            text_for_embedding = " ".join(text_parts) if text_parts else slug
            
            # Generate embedding
            print(f"  Generating embedding for: {text_for_embedding}")
            embedding = await get_embedding(text_for_embedding)
            
            if embedding is None:
                print(f"  ❌ Failed to generate embedding (API Error)")
                error_count += 1
                continue
            
            # Format embedding for PostgreSQL
            embedding_str = f"[{','.join(map(str, embedding))}]"
            
            # Update property with embedding
            try:
                await db.execute_raw(
                    '''
                    UPDATE "Property"
                    SET embedding = $1::vector
                    WHERE id = $2
                    ''',
                    embedding_str,
                    prop_id
                )
                print(f"  ✓ Successfully added embedding")
                success_count += 1
            except Exception as e:
                print(f"  ❌ Error updating property DB: {e}")
                error_count += 1
        
        print(f"\n{'='*60}")
        print(f"SUMMARY - PROPERTIES")
        print(f"{'='*60}")
        print(f"Total processed: {len(properties_needing_embeddings)}")
        print(f"✓ Successful: {success_count}")
        print(f"❌ Errors: {error_count}")
        print(f"{'='*60}")
        
    except Exception as e:
        print(f"\n❌ Property Error: {e}")
        traceback.print_exc()
    finally:
        await db.disconnect()

async def main():
    print("="*60)
    print("ADDING EMBEDDINGS TO EXISTING DATA")
    print("="*60)
    
    await add_embeddings_to_projects()
    await add_embeddings_to_properties()
    
    print("\n✓ Process complete!")

if __name__ == "__main__":
    asyncio.run(main())