from serpapi import SerpApiClient
from typing import List, Dict, Any


class Toolexecutor:
    """
    A class to execute tools, manage tool usage, and handle tool-related operations.
    """

    def __init__(self):
        self.tools: Dict[str,Dict[str, Any]] = {}

    def registerTool(self, name: str, description: str, func: callable)-> None:
        """
        Register a new tool with the executor.

        Args:
            name (str): The name of the tool.
            description (str): A brief description of the tool.
            func (callable): The function that implements the tool's functionality.
        """

        if name in self.tools:
            raise ValueError(f"Tool '{name}' is already registered.")
        
        self.tools[name] = {
            "description": description,
            "function": func
        }

    def getTool(self, name: str)->callable:
        """
        Retrieve a registed tool by its name
        """

        return self.tools.get(name, {}).get("function")

    def getAvailableTools(self)->List[str]:
        """
        Get a list of all registered tool names.

        Returns:
            List[str]: A list of registered tool names.
        """
        return "\n".join({
            f"- {name}:{info['description']}" for name, info in self.tools.items()
        })

    def executeTool(self, name:str, tool_input:str)->str:
        return str(self.getTool(name)(tool_input))

def search(query:str)-> str:
    """
    Perform a search using the SerpApi
    """

    try:
        api_key=os.getenv("SERPAPI_API_KEY")
        if not api_key:
            raise ValueError("SERPAPI_API_KEY is not set in the environment variables.")

        params={
            "engine": "google",
            "q": query,
            "api_key": api_key,
            "gl": "cn",
            "hl": "zh-cn"
        }

        client = SerpApiClient(params)
        results = client.get_dict()

        if "answer_box_list" in results:
            return "\n".join(results["answer_box_list"])
        if "answer_box" in results and "answer" in results["answer_box"]:
            return results["answer_box"]["answer"]
        if "knowledge_graph" in results and "description" in results["knowledge_graph"]:
            return results["knowledge_graph"]["description"]
        if "organic_results" in results and results["organic_results"]:
            # 如果没有直接答案，则返回前三个有机结果的摘要
            snippets = [
                f"[{i+1}] {res.get('title', '')}\n{res.get('snippet', '')}"
                for i, res in enumerate(results["organic_results"][:3])
            ]
            return "\n\n".join(snippets)

        return "No relevant information found."

    except Exception as e:
        return f"Error during search: {e}"
