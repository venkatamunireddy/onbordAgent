import os
import unittest
from unittest.mock import patch, AsyncMock, MagicMock
from agent import fetch_it_checklist
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
class TestAgent(unittest.IsolatedAsyncioTestCase):
    @patch('agent.call_gemini')
    @patch('agent.ClientSession')
    @patch('agent.stdio_client')
    async def test_fetch_it_checklist_parsing(self, mock_stdio_client, MockClientSession, mock_call_gemini):
        # 1. Mock the file_data payload structure returned by session.call_tool
        mock_file_data = MagicMock()
        mock_content = MagicMock()
        mock_content.text = "- MacBook Pro\n- Visual Studio Code"
        mock_file_data.content = [mock_content]
        # 2. Set up the mocked session
        mock_session = AsyncMock()
        mock_session.call_tool.return_value = mock_file_data
        mock_session_cm = AsyncMock()
        mock_session_cm.__aenter__.return_value = mock_session
        MockClientSession.return_value = mock_session_cm
        mock_stdio_cm = AsyncMock()
        mock_stdio_cm.__aenter__.return_value = (AsyncMock(), AsyncMock())
        mock_stdio_client.return_value = mock_stdio_cm
        # 3. Mock Gemini
        mock_call_gemini.return_value = "Mocked Gemini Output"
        # 4. Execute
        result = await fetch_it_checklist("venkatamunireddy/onbordAgent", "Backend Developer", "Alice")
        # 5. Verify the MCP tool was called with CORRECT name and split owner/repo
        mock_session.call_tool.assert_called_once_with(
            "get_file_contents", 
            arguments={
                "owner": "venkatamunireddy",
                "repo": "onbordAgent",
                "path": "checklist.md"
            }
        )
        # 6. Verify Gemini call
        mock_call_gemini.assert_called_once()
        actual_prompt = mock_call_gemini.call_args[0][0]
        self.assertIn("- MacBook Pro\n- Visual Studio Code", actual_prompt)
        self.assertIn("Alice is assigned to Backend Developer", actual_prompt)
        self.assertEqual(result, "Mocked Gemini Output")
    @unittest.skipIf(not os.environ.get("GITHUB_PERSONAL_ACCESS_TOKEN"), "Skipping real MCP test because GITHUB_PERSONAL_ACCESS_TOKEN is not set")
    async def test_real_mcp_server_integration(self):
        """Real integration test for the GitHub MCP server."""
        repo_full = "venkatamunireddy/onbordAgent"
        owner, repo = repo_full.split('/')
        github_mcp = StdioServerParameters(
            command="npx",
            args=["-y", "@modelcontextprotocol/server-github"],
            env={
                "GITHUB_PERSONAL_ACCESS_TOKEN": os.environ.get("GITHUB_PERSONAL_ACCESS_TOKEN", ""),
                "PATH": os.environ.get("PATH", "/usr/bin:/usr/local/bin")
            }
        )
        try:
            async with stdio_client(github_mcp) as (read, write):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    # Correct tool name and arguments
                    file_data = await session.call_tool(
                        "get_file_contents", 
                        arguments={"owner": owner, "repo": repo, "path": "checklist.md"}
                    )
                    self.assertIsNotNone(file_data)
                    self.assertTrue(len(file_data.content) > 0)
                    self.assertTrue(hasattr(file_data.content[0], 'text'))
                    self.assertIsInstance(file_data.content[0].text, str)
        except Exception as e:
            self.fail(f"Real MCP connection failed: {e}")
    @unittest.skipIf(not os.environ.get("GITHUB_PERSONAL_ACCESS_TOKEN"), "Skipping real MCP test because GITHUB_PERSONAL_ACCESS_TOKEN is not set")
    @patch('agent.call_gemini')
    async def test_fetch_it_checklist_real_mcp(self, mock_call_gemini):
        mock_call_gemini.return_value = "Real MCP Output"
        result = await fetch_it_checklist("venkatamunireddy/onbordAgent", "Backend Developer", "Alice")
        self.assertNotIn("MCP Error:", result)
        self.assertEqual(result, "Real MCP Output")
        mock_call_gemini.assert_called_once()
        self.assertIn("Checklist:", mock_call_gemini.call_args[0][0])
if __name__ == '__main__':
    unittest.main()