from p2c.config import load_config
from p2c.indices import compute
from p2c.models import Session

def test_indices_are_constrained_and_componentized():
 values=compute(Session(),load_config(),[],[],[],{},[],[])
 names={x.name for x in values}
 assert {'information_gathering_index','interaction_pressure_index','verifiability_density','response_latency_z'} <= names
 assert not any('deception' in x or 'credibility' in x for x in names)
 assert next(x for x in values if x.name=='information_gathering_index').components
