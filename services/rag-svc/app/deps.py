from .adapters.answerer import get_answerer
from .adapters.embedder import get_embedder
from .adapters.parser import LiteParseParser
from .adapters.vector_store import VectorStore

embedder = get_embedder()
vector_store = VectorStore()
answerer = get_answerer()
parser = LiteParseParser()
