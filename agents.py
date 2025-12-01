import os
import google.generativeai as genai
from prisma import Prisma
import json
from cache import get_cached_response, set_cached_response

# Configure Gemini - use GOOGLE_API_KEY to match .env file
genai.configure(api_key=os.getenv("GEMINI_API_KEY"))

async def get_embedding(text: str):
    try:
        # The older library uses this top-level async function
        resp = await genai.embed_content_async(
            model="models/text-embedding-004",
            content=text,
            task_type="retrieval_document" # Optional: improves quality for retrieval
        )
        
        # In the old SDK, the response is a dictionary, not an object with attributes
        if 'embedding' in resp:
            embedding = resp['embedding']
            
            # Pad with zeros if needed (768 -> 1536)
            if len(embedding) == 768:
                embedding.extend([0.0] * 768)
                
            return embedding
        return [0.0] * 1536  # Return zero vector instead of empty list on failure
        
    except Exception as e:
        print(f"Error generating embedding: {e}")
        # Return a zero-vector to prevent "vector must have at least 1 dimension" error
        return [0.0] * 1536

class MasterAgent:
    def __init__(self):
        self.model = genai.GenerativeModel('gemini-2.5-flash')

    async def get_intent(self, query: str) -> str:
        prompt = f"""
        Analyze the following user query and determine the intent.
        Return ONLY one of the following strings: 'PROPERTY_SEARCH' or 'GENERAL_CHAT'.
        
        Query: {query}
        """
        response = self.model.generate_content(prompt)
        intent = response.text.strip().upper()
        if "PROPERTY" in intent:
            return "PROPERTY_SEARCH"
        return "GENERAL_CHAT"

class PropertyAgent:
    def __init__(self, db: Prisma):
        self.db = db
        self.model = genai.GenerativeModel('gemini-2.5-flash')

    async def search_and_respond(self, query: str) -> dict:
        # 1. Generate embedding for the query
        query_embedding = await get_embedding(query)
        
        # Format embedding for pgvector query
        embedding_str = f"[{','.join(map(str, query_embedding))}]"

        # 2. Search Projects using raw query for vector similarity with detailed info
        projects = await self.db.query_raw(
            '''
            SELECT 
                p.id, 
                p."projectName", 
                p."projectType", 
                p."projectSummary",
                p."possessionDate",
                pa."fullAddress",
                pa.landmark,
                pa.pincode
            FROM "Project" p
            LEFT JOIN "ProjectAddress" pa ON p.id = pa."projectId"
            WHERE p.embedding IS NOT NULL
            ORDER BY p.embedding <=> $1::vector 
            LIMIT 5
            ''',
            embedding_str
        )
        
        # 3. Search Properties with comprehensive details
        properties = await self.db.query_raw(
            '''
            SELECT 
                prop.id,
                prop.slug,
                pb.name as "ownerName",
                pb."propertyCategory",
                pb."listingType",
                pd."carpetArea",
                pd."areaType",
                pd.configuration as bhk,
                pd.bathrooms,
                pd.balconies,
                pd."furnishingType",
                pd."carParking",
                pd."bikeParking",
                pd."totalFloors",
                pd."floorNo",
                pd.availability,
                pr."expectedPrice",
                pr."isNegotiable",
                pr."maintenanceCost",
                pl.address,
                pl.landmark,
                pl."locatedInside"
            FROM "Property" prop
            LEFT JOIN "PropertyBasicDetails" pb ON prop.id = pb."propertyId"
            LEFT JOIN "PropertyDetails" pd ON prop.id = pd."propertyId"
            LEFT JOIN "Pricing" pr ON prop.id = pr."propertyId"
            LEFT JOIN "PropertyLocationDetails" pl ON prop.id = pl."propertyId"
            WHERE prop.embedding IS NOT NULL
            ORDER BY prop.embedding <=> $1::vector 
            LIMIT 5
            ''',
            embedding_str
        )

        # 4. Construct detailed context and cards
        context = "Found the following relevant projects and properties:\n\n"
        cards = []
        
        if projects:
            context += "PROJECTS:\n"
            for p in projects:
                context += f"- {p.get('projectName', 'N/A')}\n"
                context += f"  Type: {p.get('projectType', 'N/A')}\n"
                context += f"  Summary: {p.get('projectSummary', 'N/A')}\n"
                context += f"  Location: {p.get('fullAddress', 'N/A')}, {p.get('landmark', '')}\n"
                context += f"  Pincode: {p.get('pincode', 'N/A')}\n"
                if p.get('possessionDate'):
                    context += f"  Possession: {p.get('possessionDate')}\n"
                context += "\n"
                
                # Create Card for Project
                cards.append({
                    "type": "PROJECT",
                    "title": p.get('projectName', 'N/A'),
                    "description": p.get('projectSummary', 'N/A')[:100] + "...",
                    "location": f"{p.get('fullAddress', 'N/A')}, {p.get('landmark', '')}",
                    "price": "N/A", # Projects might not have a single price
                    "details": {
                        "Type": p.get('projectType', 'N/A'),
                        "Possession": str(p.get('possessionDate', 'N/A'))
                    }
                })
        
        if properties:
            context += "PROPERTIES:\n"
            for p in properties:
                context += f"- Property ID: {p.get('slug', p.get('id', 'N/A'))}\n"
                context += f"  Owner: {p.get('ownerName', 'N/A')}\n"
                context += f"  Category: {p.get('propertyCategory', 'N/A')}\n"
                context += f"  Listing Type: {p.get('listingType', 'N/A')}\n"
                
                bhk = p.get('bhk')
                if bhk:
                    context += f"  Configuration: {bhk} BHK\n"
                
                carpet_area = p.get('carpetArea')
                area_type = p.get('areaType')
                if carpet_area:
                    context += f"  Carpet Area: {carpet_area} sq.ft ({area_type or 'N/A'})\n"
                
                bathrooms = p.get('bathrooms')
                if bathrooms:
                    context += f"  Bathrooms: {bathrooms}\n"
                
                balconies = p.get('balconies')
                if balconies:
                    context += f"  Balconies: {balconies}\n"
                
                furnishing = p.get('furnishingType')
                if furnishing:
                    context += f"  Furnishing: {furnishing}\n"
                
                car_parking = p.get('carParking')
                bike_parking = p.get('bikeParking')
                if car_parking or bike_parking:
                    context += f"  Parking: Car-{car_parking}, Bike-{bike_parking}\n"
                
                floor_info = p.get('floorNo')
                total_floors = p.get('totalFloors')
                if floor_info and total_floors:
                    context += f"  Floor: {floor_info} of {total_floors}\n"
                
                price = p.get('expectedPrice')
                if price:
                    context += f"  Price: ₹{price:,.0f}\n"
                
                maintenance = p.get('maintenanceCost')
                if maintenance:
                    context += f"  Maintenance: ₹{maintenance}/month\n"
                
                negotiable = p.get('isNegotiable')
                if negotiable is not None:
                    context += f"  Negotiable: {'Yes' if negotiable else 'No'}\n"
                
                availability = p.get('availability')
                if availability:
                    context += f"  Availability: {availability}\n"
                
                address = p.get('address')
                landmark = p.get('landmark')
                if address:
                    context += f"  Location: {address}"
                    if landmark:
                        context += f", Near {landmark}"
                    context += "\n"
                
                context += "\n"
                
                # Create Card for Property
                cards.append({
                    "type": "PROPERTY",
                    "title": f"{p.get('bhk', 'N/A')} BHK in {p.get('address', 'N/A')}",
                    "description": f"{p.get('propertyCategory', 'Property')} available for {p.get('listingType', 'Sale')}",
                    "location": f"{p.get('address', 'N/A')}, {p.get('landmark', '')}",
                    "price": f"₹{p.get('expectedPrice', 0):,.0f}" if p.get('expectedPrice') else "Price on Request",
                    "details": {
                        "BHK": p.get('bhk'),
                        "Area": f"{p.get('carpetArea')} sq.ft" if p.get('carpetArea') else None,
                        "Furnishing": p.get('furnishingType'),
                        "Availability": p.get('availability')
                    }
                })

        # 5. Generate response with detailed context and follow-up questions
        prompt = f"""
        You are a helpful real estate assistant. Use the following context to answer the user's query.
        Provide specific details about properties including carpet area, price, location, and amenities.
        If the context doesn't contain the exact answer, provide the closest matches and explain what information is available.
        
        IMPORTANT: You must return the response in valid JSON format with the following structure:
        {{
            "answer": "Your natural language response here...",
            "followup_question": "Your single follow-up question here...",
            "options_for_followup_questions": ["Option 1", "Option 2", "Option 3"]
        }}
        
        - "answer": The main response to the user.
        - "followup_question": ONE relevant follow-up question to help narrow down the search (e.g., "What is your budget?" OR "Preferred furnishing?"). ALWAYS try to ask a follow-up question to keep the conversation engaging, unless the user's intent is clearly to end the chat.
        - "options_for_followup_questions": A list of options corresponding to the follow-up question (e.g., ["Fully Furnished", "Semi Furnished"] or ["Under 1 Cr", "1-2 Cr"]).
        
        Context:
        {context}
        
        User Query: {query}
        """
        response = self.model.generate_content(prompt, generation_config={"response_mime_type": "application/json"})
        try:
            result = json.loads(response.text)
            result["cards"] = cards # Append cards to the result
            return result
        except json.JSONDecodeError:
            # Fallback if JSON parsing fails
            return {
                "answer": response.text,
                "followup_question": None,
                "options_for_followup_questions": [],
                "cards": cards
            }

class GeneralChatAgent:
    def __init__(self):
        self.model = genai.GenerativeModel('gemini-2.5-flash')

    async def respond(self, query: str) -> str:
        prompt = f"""
        You are a helpful assistant. Answer the user's query politely and concisely.
        
        User Query: {query}
        """
        response = self.model.generate_content(prompt)
        return response.text

async def process_query(query: str, db: Prisma):
    # Check cache first
    cached = get_cached_response(query)
    if cached:
        # If cached is a dict (new format), return it
        if isinstance(cached, dict):
            # Ensure intent is re-evaluated or stored? 
            # If we store full response, we might store intent too, but let's re-evaluate intent 
            # or just trust the cache if it was stored with intent?
            # The current structure stores response_data (answer, cards, etc) but not intent in the value passed to set_cached_response below.
            # Let's see what we pass to set_cached_response... we pass response_data["answer"] currently.
            # We need to change that to pass the whole response_data.
            
            # If we change set_cached_response to store the whole dict, then cached will be that dict.
            master = MasterAgent()
            intent = await master.get_intent(query)
            
            return {
                "intent": intent,
                "response": cached.get("answer", ""),
                "followup_question": cached.get("followup_question"),
                "options_for_followup_questions": cached.get("options_for_followup_questions", []),
                "cards": cached.get("cards", [])
            }
        
        # Legacy plain text cache
        master = MasterAgent()
        intent = await master.get_intent(query)
        return {
            "intent": intent,
            "response": cached,
            "followup_question": None,
            "options_for_followup_questions": [],
            "cards": []
        }

    master = MasterAgent()
    intent = await master.get_intent(query)
    
    response_data = {}
    if intent == "PROPERTY_SEARCH":
        agent = PropertyAgent(db)
        response_data = await agent.search_and_respond(query)
    else:
        agent = GeneralChatAgent()
        text_response = await agent.respond(query)
        response_data = {
            "answer": text_response,
            "followup_question": None,
            "options_for_followup_questions": [],
            "cards": []
        }
    
    # Cache the response
    # We now store the full response_data dictionary (answer, cards, followups)
    set_cached_response(query, response_data)
    
    return {
        "intent": intent,
        "response": response_data["answer"],
        "followup_question": response_data.get("followup_question"),
        "options_for_followup_questions": response_data.get("options_for_followup_questions", []),
        "cards": response_data.get("cards", [])
    }
