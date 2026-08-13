from p2c.collision import match
from p2c.config import load_config
from p2c.models import Claim, CollisionOutcome, Exhibit

def test_collision_all_outcomes():
 claims=[Claim(text='Ledger payment $340',verifiable_details=['$340']),Claim(text='Ledger payment $314',verifiable_details=['$314']),Claim(text='I worked hard',unverifiable_details=['hard']),Claim(text='Drawer 2 log',verifiable_details=['Drawer 2'])]
 exhibits=[Exhibit('a','ledger',authenticated=True,content_summary='ledger payment says 314'),Exhibit('b','Drawer 2 log',authenticated=False,content_summary='Drawer 2 log')]
 _, links=match(claims,exhibits,load_config())
 assert CollisionOutcome.CONTRADICTED in [x.outcome for x in links]
 assert CollisionOutcome.CORROBORATED in [x.outcome for x in links]
 assert CollisionOutcome.UNVERIFIABLE_AS_FRAMED in [x.outcome for x in links]
 assert CollisionOutcome.UNEXAMINED in [x.outcome for x in links]


def test_collision_requires_authenticated_specific_anchor_and_bound_value():
 claims = [
  Claim(text='Okay. Is this about the deposit thing from last month?', verifiable_details=['last month']),
  Claim(text='If the log says 340 was missing on the 18th, I need to review it.', verifiable_details=['log', '18th']),
 ]
 exhibits = [
  Exhibit('EX-1', 'deposit slips', authenticated=True, content_summary='Deposits were reviewed during the month.'),
  Exhibit('EX-2', 'payment log', authenticated=True, content_summary='The payment log states a 314 variance on the 18th.'),
 ]
 _, links = match(claims, exhibits, load_config())
 greeting = [link for link in links if link.claim_id == claims[0].claim_id]
 conflict = next(link for link in links if link.claim_id == claims[1].claim_id and link.exhibit_id == 'EX-2')
 assert all(link.outcome is CollisionOutcome.UNEXAMINED for link in greeting)
 assert conflict.outcome is CollisionOutcome.CONTRADICTED
 assert "anchor '18'" in conflict.basis and '340' in conflict.basis and '314' in conflict.basis
