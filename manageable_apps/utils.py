from collections import defaultdict
import json
import jsonschema


class Graph:
    def __init__(self, vertices):
        global defaultdict
        self.graph = defaultdict(list)  # dictionary containing adjacency List
        self.V = vertices  # No. of vertices

    # function to add an edge to graph
    def add_edge(self, u, v):
        self.graph[u].append(v)

        # A recursive function used by topologicalSort

    def topological_sort_util(self, v, visited, stack):

        # Mark the current node as visited.
        visited[v] = True

        # Recur for all the vertices adjacent to this vertex
        for i in self.graph[v]:
            if not visited[i]:
                self.topological_sort_util(i, visited, stack)

                # Push current vertex to stack which stores result
        stack.insert(0, v)

        # The function to do Topological Sort

    def topological_sort(self):
        # Mark all the vertices as not visited
        visited = [False] * self.V
        stack = []

        # Call the recursive helper function to store Topological
        # Sort starting from all vertices one by one
        for i in range(self.V):
            if not visited[i]:
                self.topological_sort_util(i, visited, stack)

        return stack


class WorkFlow:
    def __init__(self, workflow_data):
        self.workflow = workflow_data["workflow"]
        self.actions = workflow_data["actions"] or []
        self.states = workflow_data["states"] or []
        self.current_op = None

    def get_next_operators(self, op_id=None):
        if not op_id:
            op_id = self.current_op

        links = self.workflow["links"]
        prev_op = []
        for i, j in links.items():
            if j["fromOperator"] == op_id:
                prev_op.append((j["fromConnector"], j["toOperator"]))
        return prev_op

    def get_branch(self, operator):
        true_link, false_link = None, None
        next_op = self.get_next_operators(operator)
        if next_op:
            if len(next_op) > 1:
                true_link, false_link = next_op
            else:
                if next_op[0][0] == "output_2":
                    false_link = next_op[0]
                else:
                    true_link = next_op[0]
        return true_link, false_link

    def get_execution_flow(self):
        workflow = self.workflow
        if not workflow:
            workflow = {"operators": {}, "links": {}}
        workflow_operators = [*workflow["operators"]]
        g = Graph(len(workflow_operators))

        for i in workflow["links"].keys():
            link = workflow["links"][i]
            if link.get("fromOperator") in workflow_operators and link.get("toOperator") in workflow_operators:
                g.add_edge(
                    workflow_operators.index(link.get("fromOperator")),
                    workflow_operators.index(link.get("toOperator")),
                )

        sequences = g.topological_sort()

        return sequences, workflow_operators

    def get_sorted_actions_and_states(self):
        sequences, workflow_operators = self.get_execution_flow()

        operators = []
        states = []
        for seq in sequences:
            operators.append(workflow_operators[seq])
            if not any(
                [
                    state
                    for state in states
                    if state["state"] == workflow_operators[seq].split("~:~")[0]
                ]
            ):
                states.extend(
                    [
                        state
                        for state in self.states
                        if state["state"] == workflow_operators[seq].split("~:~")[0]
                    ]
                )

        actions = []
        for operator in operators:
            for action in self.actions:
                if action["opid"] == operator:
                    actions.append(action)

        return states, actions


ACTION_SCHEMA = {
    "type": "object",
    "properties": {
        "uid": {
            "type": "string",
            "pattern": "^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$",
        },
        "name": {"type": "string", "minimum": 1},
        "assignedUser": {
            "type": ["null", "object"],
            "properties": {"username": {"type": "string"}},
        },
        "states": {
            "type": "array",
            "minItems": 1,
            "items": {
                "type": "object",
                "properties": {
                    "state": {"type": "string"},
                    "colour": {
                        "type": "string",
                    },
                    "textColour": {
                        "type": "string",
                    },
                    "uid": {
                        "type": "string",
                        "pattern": "^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$",
                    },
                },
                "required": ["state", "colour", "uid", "textColour"],
            },
        },
        "opid": {"type": "string"},
        # "data": {"type": ["object", None]},
        "fields": {"type": "array"},
        # "parent": {"type": ["string", None]}
    },
    "required": ["uid", "name", "opid", "states"],
}


def action_schema_validator(actions):
    for action in actions:
        json_data = json.dumps(action)

        try:
            jsonschema.validate(instance=json.loads(json_data), schema=ACTION_SCHEMA)
        except jsonschema.exceptions.ValidationError as e:
            print(f"Validation error: {e.message}")
            raise