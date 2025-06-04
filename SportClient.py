import os
import json
import re
from datetime import datetime

from dkg.constants import Environments, BlockchainIds
from dotenv import load_dotenv
from dkg import DKG
from dkg.providers import NodeHTTPProvider, BlockchainProvider
from openai import OpenAI

load_dotenv()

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

        # Define our knowledge structure
        self.structure_info = """
        We use three distinct schema.org types:
        1. SportsEvent: For basketball games/matches
        2. Person: For players
        3. SportsTeam: For teams

        Each type has its own structure:

        === SportsEvent (Game/Match) ===
        - Properties: name, startDate, sport, homeTeam, awayTeam, result
        - Identifier: event:{date}:{home_team}vs{away_team}

        === Person (Player) ===
        - Properties: name, affiliation (team), statistic
        - Identifier: player:{normalized_name}

        === SportsTeam ===
        - Properties: name, athlete (players)
        - Identifier: team:{normalized_name}
        """

    def process_user_input(self, user_input):
        """Handle all user interactions with focus on basketball"""
        # First try DKG knowledge graph
        dkg_result = self.query_dkg(user_input)
        if dkg_result and len(dkg_result) > 0:
            return {
                "source": "DKG",
                "response": dkg_result,
                "action": "retrieved"
            }

        # If no results, generate knowledge with AI
        structured_data = self.generate_structured_data(user_input)

        # Add unique identifiers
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
            # Generate SPARQL with awareness of multiple types
            sparql = client.chat.completions.create(
                model="gpt-4-turbo",
                messages=[
                    {
                        "role": "system",
                        "content": f"""
                        Generate SPARQL queries for basketball knowledge using schema.org vocabulary.
                        {self.structure_info}

                        We have three entity types:
                        1. SportsEvent (games/matches)
                        2. Person (players)
                        3. SportsTeam (teams)

                        Important guidelines:
                        1. Use PREFIX schema: <https://schema.org/>
                        2. Determine query type based on user input:
                           - Game queries: ?event a schema:SportsEvent
                           - Player queries: ?player a schema:Person
                           - Team queries: ?team a schema:SportsTeam
                        3. Use FILTER (CONTAINS(LCASE(?sport), "basketball")) for games
                        4. For player names, use FILTER regex for partial matches
                        5. Limit results to 10 with ORDER BY DESC(?date) for events
                        6. Return ONLY the SPARQL query without any additional text.

                        Example SPARQL Queries:

                        Example 1: Get player statistics
                        PREFIX schema: <https://schema.org/>
                        SELECT ?player ?statName ?statValue WHERE {{
                          ?player a schema:Person ;
                                  schema:statistic ?stat .
                          ?stat schema:name ?statName ;
                                schema:value ?statValue .
                          FILTER(CONTAINS(LCASE(?player), "lebron"))
                        }}

                        Example 2: Get game details
                        PREFIX schema: <https://schema.org/>
                        SELECT ?event ?date ?homeTeam ?awayTeam ?result
                        WHERE {{
                          ?event a schema:SportsEvent ;
                                 schema:startDate ?date ;
                                 schema:homeTeam ?homeTeam ;
                                 schema:awayTeam ?awayTeam ;
                                 schema:result ?result .
                          FILTER(CONTAINS(LCASE(?sport), "basketball"))
                          FILTER(xsd:date(?date) = "2023-05-02"^^xsd:date)
                        }}

                        Example 3: Get team roster
                        PREFIX schema: <https://schema.org/>
                        SELECT ?team ?player
                        WHERE {{
                          ?team a schema:SportsTeam ;
                                schema:name "Los Angeles Lakers" ;
                                schema:athlete ?player .
                          ?player a schema:Person .
                        }}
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
        """Convert natural language to structured JSON-LD"""
        try:
            response = client.chat.completions.create(
                model="gpt-4-turbo",
                messages=[
                    {
                        "role": "system",
                        "content": f"""
                        Create basketball knowledge in JSON-LD using schema.org. Choose the most appropriate type:

                        1. For player information: use type "Person"
                        2. For team information: use type "SportsTeam"
                        3. For game events: use type "SportsEvent"

                        Identifier rules:
                        - Players: "player:{{normalized_name}}" (e.g., "player:lebron_james")
                        - Teams: "team:{{normalized_name}}" (e.g., "team:los_angeles_lakers")
                        - Events: "event:{{date}}:{{home_team}}_vs_{{away_team}}" (e.g., "event:2023-05-02:lakers_vs_warriors")

                        === Player (Person) ===
                        {{
                          "@context": "https://schema.org",
                          "@type": "Person",
                          "@id": "player:lebron_james",
                          "name": "LeBron James",
                          "affiliation": {{
                            "@id": "team:los_angeles_lakers",
                            "name": "Los Angeles Lakers"
                          }},
                          "statistic": [
                            {{
                              "@type": "PropertyValue",
                              "name": "points",
                              "value": 27.1
                            }},
                            {{
                              "@type": "PropertyValue",
                              "name": "rebounds",
                              "value": 7.5
                            }}
                          ]
                        }}

                        === Team (SportsTeam) ===
                        {{
                          "@context": "https://schema.org",
                          "@type": "SportsTeam",
                          "@id": "team:los_angeles_lakers",
                          "name": "Los Angeles Lakers",
                          "athlete": [
                            {{
                              "@id": "player:lebron_james",
                              "name": "LeBron James"
                            }},
                            {{
                              "@id": "player:anthony_davis",
                              "name": "Anthony Davis"
                            }}
                          ]
                        }}

                        === Match (SportsEvent) ===
                        {{
                          "@context": "https://schema.org",
                          "@type": "SportsEvent",
                          "@id": "event:2023-05-02:lakers_vs_warriors",
                          "name": "Lakers vs Warriors",
                          "startDate": "2023-05-02",
                          "sport": "Basketball",
                          "homeTeam": {{
                            "@id": "team:los_angeles_lakers",
                            "name": "Los Angeles Lakers"
                          }},
                          "awayTeam": {{
                            "@id": "team:golden_state_warriors",
                            "name": "Golden State Warriors"
                          }},
                          "result": "Lakers won 121-115"
                        }}

                        Rules:
                        - Normalize names: lowercase, replace spaces with underscores, remove special characters
                        - Use current date/year when specific dates aren't mentioned
                        - For statistics, only include: points, rebounds, assists, steals, blocks
                        - Always include "source" field: "source": "Generated from: {{user_input}}"
                        - Only generate ONE entity per request
                        - Use realistic statistic values
                        - For match IDs, ALWAYS sort team names alphabetically after normalization
                        - Lakers vs Warriors becomes "lakers_vs_warriors" (not "warriors_vs_lakers")
                        - This ensures same match always has same ID regardless of team order, if they are on the same day of course
                        """
                    },
                    {"role": "user", "content": user_input}
                ]
            )
            return json.loads(response.choices[0].message.content)

        except Exception as e:
            print(f"AI generation failed: {str(e)}")
            return {
                "@context": "https://schema.org",
                "@type": "SportsEvent",
                "name": "Basketball Game",
                "description": "Could not generate data for this request"
            }

    def add_identifiers(self, structured_data):
        """Add consistent identifiers to entities"""
        entity_type = structured_data.get("@type", "")
        entity_name = structured_data.get("name", "")

        if entity_type == "SportsEvent":
            # Match/Game - ensure consistent team order in ID
            date = structured_data.get("startDate", datetime.now().strftime("%Y-%m-%d"))

            # Get team names and normalize
            home_team = structured_data["homeTeam"].get("name", "unknown")
            away_team = structured_data["awayTeam"].get("name", "unknown")
            home_norm = self.normalize_name(home_team)
            away_norm = self.normalize_name(away_team)

            # Sort teams alphabetically for consistent ID
            teams_sorted = sorted([home_norm, away_norm])
            team_part = f"{teams_sorted[0]}_vs_{teams_sorted[1]}"

            structured_data["@id"] = f"event:{date}:{team_part}"

        elif entity_type == "Person":
            # Player
            normalized_name = self.normalize_name(entity_name)
            structured_data["@id"] = f"player:{normalized_name}"

        elif entity_type == "SportsTeam":
            # Team
            normalized_name = self.normalize_name(entity_name)
            structured_data["@id"] = f"team:{normalized_name}"

        # Add source information
        structured_data["source"] = f"Generated from: {structured_data.get('source', 'User input')}"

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
        return normalized.strip('_')

    def store_knowledge(self, structured_data):
        """Store knowledge in DKG and return UAL"""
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
