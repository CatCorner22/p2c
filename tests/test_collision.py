from p2c.collision import match
from p2c.config import load_config
from p2c.models import Claim, CollisionOutcome, Exhibit


def test_collision_all_outcomes():
 claims=[Claim(text='Ledger payment $340',verifiable_details=['$340']),Claim(text='Ledger payment $314',verifiable_details=['$314']),Claim(text='I worked hard',unverifiable_details=['hard']),Claim(text='Drawer 2 log',verifiable_details=['Drawer 2'])]
 exhibits=[Exhibit('a','ledger',authenticated=True,content_summary='ledger payment says 314'),Exhibit('b','Drawer 2 log',authenticated=False,content_summary='Drawer 2 log')]
 _, links=match(claims,exhibits,load_config())
 assert CollisionOutcome.CORROBORATED in [x.outcome for x in links]
 assert CollisionOutcome.UNVERIFIABLE_AS_FRAMED in [x.outcome for x in links]
 assert CollisionOutcome.UNEXAMINED in [x.outcome for x in links]


def test_deictic_record_context_is_not_enough_to_bind_a_value_conflict():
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
 deictic = next(link for link in links if link.claim_id == claims[1].claim_id and link.exhibit_id == 'EX-2')
 assert all(link.outcome is CollisionOutcome.UNEXAMINED for link in greeting)
 assert deictic.outcome is CollisionOutcome.UNEXAMINED
 assert 'predicate/polarity' in deictic.basis


def test_matching_amount_without_aligned_predicate_and_polarity_is_unexamined():
 claims = [
  Claim(text='I did not take $340', verifiable_details=['$340']),
  Claim(text='I found $340', verifiable_details=['$340']),
 ]
 exhibits = [
  Exhibit('EX-1', 'cash ledger', authenticated=True, content_summary='The ledger records a $340 shortage.'),
 ]

 _, links = match(claims, exhibits, load_config())

 assert links
 assert all(link.outcome is CollisionOutcome.UNEXAMINED for link in links)
 assert all('predicate/polarity' in link.basis for link in links)


def test_shared_verb_and_amount_do_not_bind_different_actors_and_objects():
 claims = [
  Claim(text='I paid $340 to Bob.', verifiable_details=['$340', 'Bob']),
 ]
 exhibits = [
  Exhibit(
   'EX-1',
   'payment record',
   authenticated=True,
   content_summary='Alice paid $340 to Carol.',
  ),
 ]

 _, links = match(claims, exhibits, load_config())

 assert links
 assert all(link.outcome is CollisionOutcome.UNEXAMINED for link in links)


def test_shared_date_does_not_bind_unrelated_amount_predicates():
 claims = [
  Claim(text='The payment was $340 on the 18th.', verifiable_details=['$340', '18th']),
 ]
 exhibits = [
  Exhibit(
   'EX-1',
   'inventory ledger',
   authenticated=True,
   content_summary='The ledger shows a $314 inventory variance on the 18th.',
  ),
 ]

 _, links = match(claims, exhibits, load_config())

 assert links
 assert all(link.outcome is CollisionOutcome.UNEXAMINED for link in links)


def test_narrow_exact_proposition_can_still_be_corroborated():
 claims = [
  Claim(text='Alice paid $340 to Bob.', verifiable_details=['$340', 'Alice', 'Bob']),
 ]
 exhibits = [
  Exhibit(
   'EX-1',
   'payment record',
   authenticated=True,
   content_summary='Alice paid $340 to Bob.',
  ),
 ]

 _, links = match(claims, exhibits, load_config())

 assert any(link.outcome is CollisionOutcome.CORROBORATED for link in links)


def test_narrow_same_proposition_with_bound_different_amount_is_contradicted():
 cases = [
  (
   Claim(
    text='Alice paid $340 to Bob on the 18th.',
    verifiable_details=['$340', 'Alice', 'Bob', '18th'],
   ),
   Exhibit(
    'EX-DATE',
    'payment record',
    authenticated=True,
    content_summary='Alice paid $314 to Bob on the 18th.',
   ),
   "anchor '18'",
  ),
  (
   Claim(
    text='Alice paid $340 to Bob for invoice INV-2024.',
    verifiable_details=['$340', 'Alice', 'Bob', 'INV-2024'],
   ),
   Exhibit(
    'EX-ID',
    'invoice record',
    authenticated=True,
    content_summary='Alice paid $314 to Bob for invoice INV-2024.',
   ),
   "anchor 'inv-2024'",
  ),
 ]

 for claim, exhibit, expected_anchor in cases:
  _, links = match([claim], [exhibit], load_config())
  assert len(links) == 1
  assert links[0].outcome is CollisionOutcome.CONTRADICTED
  assert expected_anchor in links[0].basis
  assert '340' in links[0].basis and '314' in links[0].basis


def test_different_polarity_prevents_bound_amount_contradiction():
 claim = Claim(
  text='Alice did not pay $340 to Bob on the 18th.',
  verifiable_details=['$340', 'Alice', 'Bob', '18th'],
 )
 exhibit = Exhibit(
  'EX-1',
  'payment record',
  authenticated=True,
  content_summary='Alice paid $314 to Bob on the 18th.',
 )

 _, links = match([claim], [exhibit], load_config())

 assert links[0].outcome is CollisionOutcome.UNEXAMINED


def test_two_negated_value_absences_are_not_contradictory():
 claim = Claim(
  text='The log does not show a $340 variance on the 18th.',
  verifiable_details=['$340', 'log', '18th'],
 )
 exhibit = Exhibit(
  'EX-1',
  'audit log',
  authenticated=True,
  content_summary='The log does not show a $314 variance on the 18th.',
 )

 _, links = match([claim], [exhibit], load_config())

 assert links[0].outcome is CollisionOutcome.UNEXAMINED
