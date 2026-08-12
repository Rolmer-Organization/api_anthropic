import ast
import operator

# Operadores aritmeticos aceitos na calculadora segura. So estes - nenhuma
# chamada de funcao, atributo, indice ou nome de variavel passa por
# _evaluate_expression, entao nao ha como a expressao alcancar algo alem
# de aritmetica pura (diferente de eval()/exec(), que rodariam qualquer
# codigo Python).
_BINARY_OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}
_UNARY_OPERATORS = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}


def _evaluate_expression(expression: str) -> float:
    """Avalia uma expressao aritmetica (ex: '2 + 2 * (3 - 1)') sem usar
    eval()/exec(). Percorre a arvore sintatica (ast) manualmente e so
    aceita numeros, +, -, *, /, //, %, ** e parenteses - qualquer outro
    no (nome de variavel, chamada de funcao etc.) vira ValueError.
    """
    try:
        tree = ast.parse(expression, mode="eval")
    except SyntaxError as e:
        raise ValueError(f"expressao invalida: {expression!r}") from e
    return _eval_node(tree.body)


def _eval_node(node: ast.AST) -> float:
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _BINARY_OPERATORS:
        left = _eval_node(node.left)
        right = _eval_node(node.right)
        return _BINARY_OPERATORS[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY_OPERATORS:
        return _UNARY_OPERATORS[type(node.op)](_eval_node(node.operand))
    raise ValueError(f"operacao nao permitida na expressao: {ast.dump(node)}")


class CalculatorTool:
    """Implementa a tool 'calc' (ver TOOL_DEFINITIONS em tools_service.py).

    Recebe o `tool_input` que o modelo montou a partir do input_schema
    declarado ({"expression": "..."}) e devolve o resultado como texto -
    esse texto vira o `content` do tool_result mandado de volta pro modelo.
    """

    def execute(self, tool_input: dict) -> str:
        expression = tool_input.get("expression", "")
        result = _evaluate_expression(expression)
        return str(result)
