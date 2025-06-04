import os
import json
import hashlib
import re
from datetime import datetime

from dkg.constants import Environments, BlockchainIds
from dotenv import load_dotenv
from dkg import DKG
from dkg.providers import NodeHTTPProvider, BlockchainProvider
from openai import OpenAI

# Load environment variables
load_dotenv()

# Initialize OpenAI client
client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))


class BasketballKnowledgeAgent:
    def __init__(self):
        """Initialize agent with DKG as structured memory"""
        self.dkg = DKG(
            NodeHTTPProvider(
                "https://v6-pegasus-node-03.origin-trail.network:8900"
            ),
            BlockchainProvider(
                Environments.TESTNET.value,
                BlockchainIds.NEUROWEB_TESTNET.value
            )
        )
        print("Basketball Knowledge Agent initialized")
        # Define our knowledge structure for SPARQL generation
        self.structure_info = """
        Our basketball knowledge uses schema.org vocabulary with this structure:
        - Root type: SportsEvent
        - Properties: name, startDate, sport (always "Basketball")
        - competitor: array of SportsTeam objects
          - Each team has: name and athlete (array of Person objects)
        - Each athlete has: name and statistic (array of PropertyValue objects)
          - Statistic properties: name (e.g., "points", "rebounds") and value (number)
        - Result: game outcome description
        - All entities should have unique @id properties using our identifier patterns
        """

        # Identifier patterns
        self.id_patterns = {
            "player": "player:{normalized_name}",
            "team": "team:{normalized_name}",
            "event": "event:{date}:{team1}vs{team2}"
        }

    def process_user_input(self, user_input):
        """Handle all user interactions with focus on basketball"""
        # First try DKG knowledge graph for basketball info
        dkg_result = self.query_dkg(user_input)
        if dkg_result and len(dkg_result) > 0:
            return {
                "source": "DKG",
                "response": dkg_result,
                "action": "retrieved"
            }

        # If no results in DKG, generate basketball knowledge with AI
        structured_data = self.generate_structured_data(user_input)

        # Add unique identifiers to all entities
        structured_data = self.add_identifiers(structured_data)

        ual = self.store_knowledge(structured_data)
        return {
            "source": "AI-generated",
            "response": structured_data,
            "action": "stored",
            "ual": ual
        }

    def query_dkg(self, user_input):
        """Search DKG for relevant basketball knowledge"""
        try:
            # Generate basketball-specific SPARQL with structure awareness
            sparql = client.chat.completions.create(
                model="gpt-4-turbo",
                messages=[
                    {
                        "role": "system",
                        "content": f"""
                        Generate SPARQL queries for basketball knowledge using schema.org vocabulary.
                        {self.structure_info}

                        Important guidelines:
                        1. Use PREFIX schema: <https://schema.org/>
                        2. Always filter for basketball: FILTER (CONTAINS(LCASE(?sport), "basketball"))
                        3. Structure queries to match our data model:
                           - Query for SportsEvent -> competitor (SportsTeam) -> athlete (Person) -> statistic
                        4. Handle these basketball query types:
                           - Player stats: SELECT ?player ?playerId ?statName ?statValue ?date
                           - Team results: SELECT ?team ?teamId ?result ?date
                           - Game details: SELECT ?event ?eventId ?date ?homeTeam ?awayTeam ?result
                        5. For player names, use FILTER regex for partial matches
                        6. Limit results to 10 with ORDER BY DESC(?date)
                        7. Use OPTIONAL for statistics to handle queries without stats
                        8. Return ONLY the SPARQL query without any additional text.

                        Example SPARQL Queries:

                        Example 1: Get all statistics for all players
                        PREFIX schema: <https://schema.org/>
                        SELECT ?player ?statName ?statValue WHERE {{
                          ?player schema:statistic ?stat .
                          ?stat schema:name ?statName .
                          ?stat schema:value ?statValue .
                        }}

                        Example 2: Find players with more than 30 points
                        PREFIX schema: <https://schema.org/>
                        PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>
                        SELECT DISTINCT ?playerName ?points
                        WHERE {{
                          ?player a schema:Person ;
                                  schema:name ?playerName ;
                                  schema:statistic ?stat .
                          ?stat schema:name "points" ;
                                schema:value ?pointsLiteral .
                          BIND(xsd:integer(?pointsLiteral) AS ?points)
                          FILTER(?points > 30)
                        }}

                        Use these patterns as inspiration for your queries.
                        """
                    },
                    {
                        "role": "user",
                        "content": f"Basketball query: {user_input}"
                    }
                ]
            ).choices[0].message.content

            # Execute query
            print(f"Generated SPARQL: {sparql}")
            return self.dkg.graph.query(sparql)

        except Exception as e:
            print(f"SPARQL query failed: {str(e)}")
            return None

    def generate_structured_data(self, user_input):
        """Convert natural language to structured basketball JSON-LD"""
        try:
            response = client.chat.completions.create(
                model="gpt-4-turbo",
                messages=[
                    {
                        "role": "system",
                        "content": f"""
                        Create JSON-LD for basketball knowledge using schema.org vocabulary.
                        {self.structure_info}

                        Important rules for identifiers:
                        1. For players: Use "player:'normalized_name'" (e.g., "player:lebron_james")
                        2. For teams: Use "team:'normalized_name'" (e.g., "team:los_angeles_lakers")
                        3. For events: Use "event:'date':'team1'vs'team2'" (e.g., "event:2023-05-02:lakers_vs_warriors")

                        Flexible structures based on query type:

                        1. For player statistics (Where asked something about player) (e.g., "LeBron James stats"):
                           {{
                             "@context": "https://schema.org",
                             "@type": "SportsEvent",
                             "name": "Career Statistics: {{player_name}}",
                             "startDate": "{{debut_year}}-01-01",
                             "sport": "Basketball",
                             "competitor": [
                               {{
                                 "@type": "SportsTeam",
                                 "@id": "team:{{normalized_team_name}}",
                                 "name": "{{current_team}}",
                                 "athlete": [
                                   {{
                                     "@type": "Person",
                                     "@id": "player:{{normalized_player_name}}",
                                     "name": "{{player_name}}",
                                     "statistic": [
                                       {{"@type": "PropertyValue", "name": "points", "value": number}},
                                       {{"@type": "PropertyValue", "name": "rebounds", "value": number}},
                                       {{"@type": "PropertyValue", "name": "assists", "value": number}},
                                       // Other stats
                                     ]
                                   }}
                                 ]
                               }}
                             ]
                           }}

                        2. For game results (When asked something about the game result)(e.g., "Lakers vs Warriors 2023"):
                           {{
                             "@context": "https://schema.org",
                             "@type": "SportsEvent",
                             "@id": "event:{{date}}:{{normalized_team1}}_vs_{{normalized_team2}}",
                             "name": "{{team1}} vs {{team2}}",
                             "startDate": "{{date}}",
                             "sport": "Basketball",
                             "competitor": [
                               {{
                                 "@type": "SportsTeam",
                                 "@id": "team:{{normalized_team1}}",
                                 "name": "{{team1}}",
                                 "athlete": [
                                   // Key players with stats
                                 ]
                               }},
                               {{
                                 "@type": "SportsTeam",
                                 "@id": "team:{{normalized_team2}}",
                                 "name": "{{team2}}",
                                 "athlete": [
                                   // Key players with stats
                                 ]
                               }}
                             ],
                             "result": "{{final_score}}"
                           }}

                        3. For team information (When asked something about team)(e.g., "Current Lakers roster"):
                           {{
                             "@context": "https://schema.org",
                             "@type": "SportsEvent",
                             "name": "{{team}} Roster",
                             "startDate": "{{current_year}}-01-01",
                             "sport": "Basketball",
                             "competitor": [
                               {{
                                 "@type": "SportsTeam",
                                 "@id": "team:{{normalized_team}}",
                                 "name": "{{team}}",
                                 "athlete": [
                                   {{"@type": "Person", "@id": "player:{{normalized_player1}}", "name": "Player 1"}},
                                   {{"@type": "Person", "@id": "player:{{normalized_player2}}", "name": "Player 2"}},
                                   // More players
                                 ]
                               }}
                             ]
                           }}

                        Rules:
                        - Normalize names: lowercase, replace spaces with underscores, remove special characters
                        - Use current date/year when specific dates aren't mentioned
                        - For career stats, use debut year or current year
                        - Include only relevant properties based on query
                        - For statistics, only include: points, rebounds, assists, steals, blocks
                        - Result property for game outcomes
                        """
                    },
                    {"role": "user", "content": user_input}
                ]
            )
            structured = json.loads(response.choices[0].message.content)
            return structured

        except Exception as e:
            print(f"AI generation failed: {str(e)}")
            return {
                "@context": "https://schema.org",
                "@type": "SportsEvent",
                "name": "Basketball Game",
                "description": "Could not generate data for this request"
            }

    def add_identifiers(self, structured_data):
        """Add consistent identifiers to all entities in the structure"""
        # Generate event ID
        event_name = structured_data.get("name", "")
        event_date = structured_data.get("startDate", datetime.now().isoformat())
        normalized_event_name = self.normalize_name(event_name)
        structured_data["@id"] = f"event:{event_date[:10]}:{normalized_event_name}"

        # Process teams
        for team in structured_data.get("competitor", []):
            team_name = team.get("name", "")
            normalized_team_name = self.normalize_name(team_name)
            team["@id"] = f"team:{normalized_team_name}"

            # Process players
            for player in team.get("athlete", []):
                player_name = player.get("name", "")
                normalized_player_name = self.normalize_name(player_name)
                player["@id"] = f"player:{normalized_player_name}"

        # Add source information
        source = structured_data.get("source", "No source provided")
        structured_data["source"] = f"Generated from: {source}"

        return structured_data

    def normalize_name(self, name):
        """Normalize names for consistent identifiers"""
        if not name:
            return "unknown"
        # Convert to lowercase
        normalized = name.lower()
        # Replace spaces with underscores
        normalized = normalized.replace(" ", "_")
        # Remove special characters
        normalized = re.sub(r'[^a-z0-9_]', '', normalized)
        # Remove consecutive underscores
        normalized = re.sub(r'_+', '_', normalized)
        # Trim underscores from start/end
        normalized = normalized.strip('_')
        return normalized

    def store_knowledge(self, structured_data):
        """Store basketball knowledge in DKG and return UAL"""
        try:
            result = self.dkg.asset.create(structured_data)
            return result["UAL"]
        except Exception as e:
            print(f"Storage failed: {str(e)}")
            return "UAL_NOT_AVAILABLE"


def main():
    agent = BasketballKnowledgeAgent()

    try:
        node_info = agent.dkg.node.info
        print(f"Connected to DKG Node: {node_info['version']}")
    except Exception as e:
        print(f"Connection failed: {str(e)}")
        return

    while True:
        user_input = input("\nAsk about basketball (players, teams, games) or 'exit':\n> ")

        if user_input.lower() == "exit":
            break

        result = agent.process_user_input(user_input)

        print("\n=== RESULT ===")
        print(f"Source: {result['source']}")
        print(f"Action: {result['action'].upper()}")

        if result["source"] == "DKG":
            print("\nKnowledge Graph Results:")
            if result["response"]:
                for i, row in enumerate(result["response"], 1):
                    print(f"{i}. {row}")
            else:
                print("No results found")
        else:
            print("\nGenerated Knowledge Asset:")
            print(json.dumps(result["response"], indent=2))
            if "ual" in result:
                print(f"\nStored at: {result['ual']}")


if __name__ == "__main__":
    main()