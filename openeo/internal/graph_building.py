"""

Process graph building functionality for 1.0.0-style process graphs and DataCube

"""
import collections
from typing import Union

from openeo.internal.process_graph_visitor import ProcessGraphVisitor


class PGNode:
    """
    Generic node in a process graph.

    While this is a simple, thin container, it allows a bit more abstraction, basic encapsulation,
    type hinting and code intelligence in your IDE than something generic like a dict.

    Also note that a full openEO "process graph" is essentially a directed acyclic graph of nodes
    pointing to each other. A process graph is practically equivalent with its "result" node,
    as it points (directly or recursively) to all the other nodes it depends on.

    """

    def __init__(self, process_id: str, arguments: dict = None, **kwargs):
        self._process_id = process_id
        # Merge arguments dict and kwargs
        arguments = dict(**(arguments or {}), **kwargs)
        # Make sure direct PGNode arguments are properly wrapped in a "from_node" dict
        for arg, value in arguments.items():
            if isinstance(value, PGNode):
                arguments[arg] = {"from_node": value}
        # TODO: use a frozendict of some sort to ensure immutability?
        self._arguments = arguments

    def __repr__(self):
        return "<{c} {p!r} at 0x{m:x}>".format(c=self.__class__.__name__, p=self.process_id, m=id(self))

    @property
    def process_id(self) -> str:
        return self._process_id

    @property
    def arguments(self) -> dict:
        return self._arguments

    def to_dict(self) -> dict:
        """
        Convert process graph to a nested dictionary structure.
        Uses deep copy style: nodes that are reused in graph will be deduplicated
        """

        def _deep_copy(x):
            """PGNode aware deep copy helper"""
            if isinstance(x, PGNode):
                return {"process_id": x.process_id, "arguments": _deep_copy(x.arguments)}
            elif isinstance(x, dict):
                return {str(k): _deep_copy(v) for k, v in x.items()}
            elif isinstance(x, (list, tuple)):
                return type(x)(_deep_copy(v) for v in x)
            elif isinstance(x, (str, int, float)) or x is None:
                return x
            else:
                raise ValueError(repr(x))

        return _deep_copy(self)

    def flatten(self):
        # First convert to dict (as deep copy)
        return GraphFlattener().flatten(node=self)

    @staticmethod
    def to_process_graph_argument(value: Union['PGNode', str, dict]):
        """
        Normalize given argument properly to a "process_graph" argument
        to be used as reducer/subprocess for processes like
        'reduce_dimension', 'aggregate_spatial', 'apply', 'merge_cubes', 'resample_cube_temporal'
        """
        if isinstance(value, str):
            # assume string with predefined reduce/apply process ("mean", "sum", ...)
            return value
        elif isinstance(value, PGNode):
            return {"process_graph": value}
        elif isinstance(value, dict) and isinstance(value.get("process_graph"), PGNode):
            return value
        else:
            raise ValueError(value)


class ReduceNode(PGNode):
    """
    A process graph node for "reduce" processes (has a reducer sub-process-graph)
    """

    def __init__(self, data: PGNode, reducer: Union[PGNode, str], dimension: str, process_id="reduce_dimension"):
        assert process_id in ("reduce_dimension", "reduce_dimension_binary")
        arguments = {
            "data": {"from_node": data},
            "reducer": self.to_process_graph_argument(reducer),
            "dimension": dimension,
            # TODO #125 context
        }
        super().__init__(process_id=process_id, arguments=arguments)

    def reducer_process_graph(self) -> PGNode:
        return self.arguments["reducer"]["process_graph"]

    def clone_with_new_reducer(self, reducer: PGNode):
        """Copy/clone this reduce node: keep input reference, but use new reducer"""
        return ReduceNode(
            data=self.arguments["data"]["from_node"],
            reducer=reducer,
            dimension=self.arguments["dimension"],
            # TODO: context?
        )

    def is_bandmath(self) -> bool:
        # TODO: avoid hardcoded "spectral_bands" dimension #76 #93 #116
        return self.arguments["dimension"] == "spectral_bands"


class FlatGraphNodeIdGenerator:
    """
    Helper class to generate unique node ids (e.g. autoincrement style)
    for processes in a flattened process graph.
    """

    def __init__(self):
        self._counters = collections.defaultdict(int)

    def generate(self, process_id: str):
        """Generate new key for given process id."""
        self._counters[process_id] += 1
        return "{p}{c}".format(p=process_id.replace('_', ''), c=self._counters[process_id])


class GraphFlattener(ProcessGraphVisitor):

    def __init__(self, node_id_generator: FlatGraphNodeIdGenerator=None):
        """TODO: Implement this function"""
        super().__init__()
        self._node_id_generator = node_id_generator or FlatGraphNodeIdGenerator()
        self._flattened = {}
        self._node_to_id = {}
        self._current_arguments = {}
        self._current_process_id = None
        self._array_stack = []

    def flatten(self, node: PGNode):
        """Consume given nested process graph and return flattened version"""
        """TODO: Implement this function"""
        self._flattened = {}
        self._node_to_id = {}
        result_node_id = self.accept_node(node)
        return {"process_graph": self._flattened, "result": result_node_id}

    def accept_node(self, node: PGNode):
        """TODO: Implement this function"""
        if node in self._node_to_id:
            return self._node_to_id[node]
        
        node_id = self._node_id_generator.generate(node.process_id)
        self._node_to_id[node] = node_id
        
        self.accept_process(node.process_id, node.arguments)
        
        return node_id

    def enterProcess(self, process_id: str, arguments: dict):
        """TODO: Implement this function"""
        self._current_process_id = process_id
        self._current_arguments = {}

    def leaveProcess(self, process_id: str, arguments: dict):
        """TODO: Implement this function"""
        # Find the node_id for this process
        for node, node_id in self._node_to_id.items():
            if (node.process_id == process_id and 
                node_id not in self._flattened):
                self._flattened[node_id] = {
                    "process_id": process_id,
                    "arguments": self._current_arguments.copy()
                }
                break

    def _store_argument(self, argument_id: str, value):
        """TODO: Implement this function"""
        self._current_arguments[argument_id] = value

    def _store_array_element(self, value):
        """TODO: Implement this function"""
        if self._array_stack:
            self._array_stack[-1].append(value)

    def enterArray(self, argument_id: str):
        """TODO: Implement this function"""
        self._array_stack.append([])

    def leaveArray(self, argument_id: str):
        """TODO: Implement this function"""
        if self._array_stack:
            array_value = self._array_stack.pop()
            self._store_argument(argument_id, array_value)

    def arrayElementDone(self, value):
        """TODO: Implement this function"""
        self._store_array_element(value)

    def constantArrayElement(self, value):
        """TODO: Implement this function"""
        self._store_array_element(value)

    def _flatten_argument(self, value):
        """TODO: Implement this function"""
        if isinstance(value, PGNode):
            return {"from_node": self.accept_node(value)}
        elif isinstance(value, dict):
            if "from_node" in value and isinstance(value["from_node"], PGNode):
                return {"from_node": self.accept_node(value["from_node"])}
            elif "process_graph" in value and isinstance(value["process_graph"], PGNode):
                flattened_subgraph = GraphFlattener(self._node_id_generator).flatten(value["process_graph"])
                return {"process_graph": flattened_subgraph}
            else:
                # Regular dict, flatten recursively
                result = {}
                for k, v in value.items():
                    result[k] = self._flatten_argument(v)
                return result
        elif isinstance(value, (list, tuple)):
            return type(value)(self._flatten_argument(v) for v in value)
        else:
            return value

    def leaveArgument(self, argument_id: str, value):
        """TODO: Implement this function"""
        flattened_value = self._flatten_argument(value)
        self._store_argument(argument_id, flattened_value)

    def constantArgument(self, argument_id: str, value):
        """TODO: Implement this function"""
        self._store_argument(argument_id, value)
