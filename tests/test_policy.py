from p2c.config import load_config
from p2c.models import Session
from p2c.policy import evaluate

def test_policy_manual_attestation_is_a_mismatch_without_marker():
 cfg=load_config(policy_pack='us_tn_employment')
 rows=evaluate(Session(),cfg,[],[],type('E',(),{'premature_escalation':False})())
 assert any(x.requirement_id=='TN-EMP-013' and x.observed=='manual attestation not recorded' for x in rows)
 assert all(x.message=='Potential mismatch with configured policy; legal/process review required.' for x in rows)
