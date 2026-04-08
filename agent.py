import os
import requests # Keeping this import for the original logic, though it will be replaced by genai client logic.
import json
import asyncio
import logging
import uvicorn
from fastapi import FastAPI
from pydantic import BaseModel

# --- ADK Specific Imports ---
# Replaces custom BaseAgent and request calls
from google import genai
from google.genai.errors import APIError

# --- MCP Specific Imports ---
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

# --- Logging Configuration ---
logging.basicConfig(level=logging.INFO)

# ==============================================================================
# 1. FastAPI App Initialization & Data Model
# ==============================================================================
app = FastAPI(title="ADK Onboarding Orchestrator")

class OnboardingEvent(BaseModel):
    name: str
    role: str
    start_date: str
    github_username: str

# ==============================================================================
# 2. Agent Core (ADK Paradigm)
# We define a class to encapsulate the agent logic using Google ADK client.
# ==============================================================================

class GeminiClient:
    """A client wrapper for making requests to the Google Gemini API using the ADK."""
    def __init__(self, model_name: str = "models/gemini-3.1-flash-lite-preview"):
        self.model_name = model_name
        self.client = genai.Client() # ADK client automatically picks up GEMINI_API_KEY from env

    async def generate_content(self, prompt: str) -> str:
        """Make an asynchronous request to the Gemini API using the ADK client."""
        # For FastAPI best practices, we use asyncio.to_thread to run
        # the synchronous client call in a separate thread, preventing blocking.
        try:
            logging.info(f"Generating content for model: {self.model_name}")
            response = await asyncio.to_thread(
                self.client.models.generate_content,
                model=self.model_name,
                contents=prompt
            )
            return response.text
        except APIError as api_err:
            logging.error(f"Gemini API Error: {api_err}")
            return f"Gemini API Error: {api_err}"
        except Exception as e:
            logging.error(f"Gemini Request failed: {str(e)}")
            return f"Gemini Request failed: {str(e)}"

# ==============================================================================
# 3. Specific Agents Implementation (ADK Style)
# ==============================================================================

class SupervisorAgent:
    """Generates the initial onboarding plan based on role using ADK."""
    def __init__(self, gemini_client: GeminiClient):
        self.gemini_client = gemini_client

    async def create_onboarding_plan(self, event: OnboardingEvent) -> str:
        prompt = f"""
        Create a 1-paragraph onboarding plan for {event.name} joining as {event.role}.
        The plan should be professional and welcoming, outlining key first steps.
        """
        logging.info("Supervisor Agent generating plan...")
        return await self.gemini_client.generate_content(prompt)

class ITAgent:
    """Manages IT access and hardware allocation using GitHub MCP and ADK."""
    def __init__(self, gemini_client):
        self.gemini_client = gemini_client

    async def fetch_and_extract_requirements(self, repo: str, event: OnboardingEvent) -> str:
        logging.info(f"IT Agent starting MCP process for repo: '{repo}'...")

        # --- FIX: ADD MISSING MCP CONFIGURATION HERE ---
        # Define the github_mcp parameters before using them in the try block.
        github_mcp = StdioServerParameters(
            command="npx",
            args=["-y", "@modelcontextprotocol/server-github"],
            env={
                "GITHUB_PERSONAL_ACCESS_TOKEN": os.environ.get("GITHUB_PERSONAL_ACCESS_TOKEN", ""),
                "PATH": os.environ.get("PATH", "/usr/bin:/usr/local/bin")
            }
        )
        # -----------------------------------------------

        try:
            async with stdio_client(github_mcp) as (read, write):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    logging.info("MCP session initialized.")

                    owner_name, repo_name = repo.split('/')
                    file_path = "checklist.md" # <-- Use your correct filename here
                    logging.info(f"IT Agent attempting to fetch file: {file_path} from repo: {repo}") # <-- New log statement

                    file_data = await session.call_tool("get_file_contents", arguments={"owner": owner_name, "repo": repo_name, "path": file_path})
                    
                    # Ensure file data structure is correctly handled (e.g., from 'content' field in mcp response)
                    checklist_content = file_data.content[0].text
                    logging.info("Checklist fetched from GitHub.")

                    # Use ADK client to extract info from the checklist text
                    extraction_prompt = f"""
                    Checklist: {checklist_content}
                    Extract the hardware and software requirements for a {event.role}.
                    Format: {event.name} ({event.role}). Required Laptop: [Laptop Model], Required Software: [Software List].
                    """
                    logging.info("Prompting Gemini for requirement extraction...")
                    result = await self.gemini_client.generate_content(extraction_prompt)
                    logging.info("Extraction complete.")
                    return result
        except Exception as e:
            logging.error(f"IT Agent MCP Error: {e}")
            return f"IT Agent MCP Error: {e}"

# ==============================================================================
# 4. FastAPI Orchestrator Route
# ==============================================================================
@app.post("/onboard")
async def process_onboarding(event: OnboardingEvent):
    repo_name = "venkatamunireddy/onbordAgent"
    
    # Initialize ADK client
    gemini_client = GeminiClient()

    # Initialize agents, passing the ADK client instance
    supervisor_agent = SupervisorAgent(gemini_client=gemini_client)
    it_agent = ITAgent(gemini_client=gemini_client)

    # Step 1: Supervisor generates plan
    plan = await supervisor_agent.create_onboarding_plan(event)

    # Step 2: IT Agent fetches requirements from GitHub via MCP and processes with ADK
    it_report = await it_agent.fetch_and_extract_requirements(repo_name, event)
    
    return {"status": "Success", "plan": plan, "it_report": it_report}

# ==============================================================================
# 5. Uvicorn Startup Logic
# ==============================================================================
if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8080))
    # Note: To run this locally, ensure you have set GEMINI_API_KEY and GITHUB_PERSONAL_ACCESS_TOKEN
    # in your environment variables.
    uvicorn.run("agent:app", host="0.0.0.0", port=port, reload=True)