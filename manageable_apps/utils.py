from collections import defaultdict
import json
import jsonschema
import uuid
from functools import reduce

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
        self.states = workflow_data["states"] or []
        self.actions = workflow_data["actions"] or get_actions(self.states, self.workflow)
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


def get_actions(states, input_json):
    output_array = []

    # Create a dictionary to store actions by their names
    action_map = {}

    # Iterate through the links in the input JSON
    for link_id, link in input_json['links'].items():
        from_operator = input_json['operators'].get(link['fromOperator'])
        to_operator = input_json['operators'].get(link['toOperator'])

        if from_operator and to_operator:
            action_name = from_operator['properties']['action']
            assignee = from_operator['properties'].get('assignee', None)
            ai_instructions = from_operator['properties'].get('ai_instructions', None)
            ai_ref_docs = from_operator['properties'].get('ai_ref_docs', None)
            is_ai_agent = from_operator['properties'].get('isAiAgent', False)

            # Create a unique key for each action based on its name
            action_key = action_name

            state_action = next(
                (state.get('action') for state in states if state['state'] == to_operator['properties']['state']['state']), 
                None
            )

            # Check if the actionKey is already in the actionMap
            if action_key not in action_map:
                action_object = {
                    'name': action_name,
                    'parent': from_operator['properties'].get('parent'),
                    'opid': link.get('fromOperator'),
                    'states': [],
                    'assignedUser': assignee,
                    'fields': from_operator['properties'].get('fields', []),
                    'uid': from_operator['properties']['state']['uid'],
                    'aiInstructions': ai_instructions,
                    'aiRefDocs': ai_ref_docs,
                    'isAiAgent': is_ai_agent,
                }

                # Add the states for the current action
                action_object['states'].append({
                    'uid': to_operator['properties']['state']['uid'],
                    'state': to_operator['properties']['state']['state'],
                    'colour': to_operator['properties']['state']['colour'],
                    'textColour': to_operator['properties']['state']['textColour'],
                    'action': state_action,
                })

                # Add the actionObject to the outputArray
                output_array.append(action_object)

                # Mark the actionKey as processed in the actionMap
                action_map[action_key] = True
            else:
                # Action key already exists, find it in outputArray and add the state
                existing_action = next((action for action in output_array if action['name'] == action_name), None)

                if existing_action:
                    existing_action['states'].append({
                        'uid': to_operator['properties']['state']['uid'],
                        'state': to_operator['properties']['state']['state'],
                        'colour': to_operator['properties']['state']['colour'],
                        'textColour': to_operator['properties']['state']['textColour'],
                        'action': state_action,
                    })

    return output_array


def remove_duplicates_from_actions(actions):
    def reduce_states(acc, state):
        if not any(s['state'] == state['state'] for s in acc):
            acc.append(state)
        return acc

    return [
        {
            **action,
            'states': reduce(reduce_states, action['states'], [])
        } for action in actions
    ]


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


def preprocess_cf_data(user, network, data):
    """Create Cf with AI generated data"""
    general_info = preprocess_general_info(data)
    states = preprocess_state(data.get("states"))
    workflow = preprocess_triggers(data.get('triggers'), states)

    _, actions = WorkFlow({
        "workflow": workflow,
        "states": states,
        "actions": []
    }).get_sorted_actions_and_states()
    actions = remove_duplicates_from_actions(actions)

    for i in states:
        try:
            del i['top']
        except:
            pass
        try:
            del i['left']
        except:
            pass
                
    return {
        "title": general_info.get("title"),
        "description": general_info.get("description"),
        "form_title": general_info.get("form_title"),
        "columns": general_info.get("columns"),
        "workflow": workflow,
        "states": states,
        "user": user,
        "network": network,
        "actions": actions
    }

def preprocess_columns(column_data):
    columns = []
    for column in column_data:
        column_dict = {
            "attachement_type": column.get("attachement_type"),
            "label": column.get("field_name"),
            "name": column.get("field_name").lower().replace(" ", "-"),
            "required": column.get("required", False),
            "type": column.get("field_type", "text"),
            "visible": column.get("visible", True),
            "uid": str(uuid.uuid4()),
        }
        if "options" in column:
            column_dict["options"] = []
            for option in column['options']:
                column_dict["options"].append({"name": option})

        columns.append(column_dict)
    return columns

def preprocess_general_info(cf_data):
    general_info = {
        "form_title": cf_data.get("form_name", "Unnamed Form"),
        "columns": preprocess_columns(cf_data.get('form_design', [])),
        "title": cf_data.get('cf_name'),
        "description": cf_data.get('cf_description', ""),
    }
    return general_info

def preprocess_state(state_data):
    states = []
    for state in state_data:
        state_dict = {
            'uid': str(uuid.uuid4()),
            "state": state["state_name"],
            "colour": state["state_color"],
            "textColour": state.get("text_color", "#333333"),
            "actions": state.get("actions"),
            "top": state.get("top"),
            "left": state.get("left"),
        }
        states.append(state_dict)
    return states

def get_state(states, to_op_data):
    for state in states:
        if state['state'] == to_op_data:
            return state
    return None


def preprocess_triggers(trigger_data, states=None):
    point_top = 240
    point_left = 40
    link_id = 0
    links = {}
    operators = {}
    c = 0
    trigger = trigger_data[0]
    from_op = trigger['from'].replace(' ', '|')+'~:~1'
    state = get_state(states, trigger['from'])
    del state['top']
    del state['left']
    operators[from_op] = {
        'top': point_top,
        'left': point_left,
        'properties': {
            'body': '',
            'class': 'flow-start',
            'state': state,
            'title': '<span class="opid"></span>'+trigger['from'],
            'action': None,
            "fields": [],
            'inputs': {},
            'parent': None,
            'outputs': {'output-1': {'label': ''}}
        }
    }
    operators[from_op].get("properties")['action'] = trigger.get('trigger_name', '')
    operators[from_op].get("properties")['fields'] = (
                preprocess_columns(trigger.get('additional_fields', []))
            )
    for i, trigger in enumerate(trigger_data, start=1):
        from_op = trigger['from'].replace(' ', '|')+'~:~1'
        up = True
        point_left += c
        for to_op_data in trigger['to']:
            _id = str(link_id)
            to_op = to_op_data.replace(' ', '|')+'~:~1'
            state = get_state(states, to_op_data)
            top = left = None
            try:
                del state["actions"]
            except KeyError:    
                pass
            try:
                top = state["top"]
                del state["top"]
            except KeyError:    
                pass
            try:
                left = state["left"]
                del state["left"]
            except KeyError:    
                pass

            links[_id] = {
                "id": _id,
                'toOperator': to_op,
                'toConnector': 'input-1',
                'fromOperator': from_op,
                'fromConnector': 'output-1',
                'toSubConnector': 0,
                'fromSubConnector': 0        
            }
            link_id += 1
            if to_op not in operators:
                t = point_top+60 if up else point_top-60
                l = point_left
                operators[to_op] = {
                  'top': top or t,
                  'left': left or l,
                  'properties': {
                      'body': '',
                      'class': 'flow-start',
                      'state': state,
                      'title': '<span class="opid"></span>'+to_op_data,
                      'action': None,
                      "fields": [],
                      'inputs': {'input-1': {'label': ''}},
                      'parent': from_op,
                      'outputs': {'output-1': {'label': ''}}
                  }
                }
            up = False
        if from_op in operators:
            operators[from_op]["properties"]['action'] = trigger.get('trigger_name', '')
            operators[from_op]["properties"]['fields'] = (
                preprocess_columns(trigger.get('additional_fields', []))
            )
            if from_op == 'In|Planning~:~1':
                print(trigger.get('trigger_name', ''), preprocess_columns(trigger.get('additional_fields', [])))
                print(operators[from_op]["properties"])
        c += 100
        
    workflow = {
        "links": links,
        "operators": operators,
        "operatorTypes": {}
    }
    return workflow
