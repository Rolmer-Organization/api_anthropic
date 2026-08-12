from app.services.tools.calculator_tool import CalculatorTool
from app.services.tools.orders_tool import OrdersTool
from app.services.tools.weather_tool import WeatherTool


class ToolExecutor:

    def __init__(self):
        self._handlers = {
            "calc": CalculatorTool(),
            "weather": WeatherTool(),
            "orders": OrdersTool(),
        }

    def execute(self, name: str, tool_input: dict) -> str:

        handler = self._handlers.get(name)
        if handler is None:
            return f"Erro: tool '{name}' nao existe."
        try:
            return handler.execute(tool_input)
        except Exception as e:
            return f"Erro ao executar a tool '{name}': {e}"
