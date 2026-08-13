from p2c.config import load_config
from p2c.models import Claim, Session, Speaker, SpeakerRole, Utterance
from p2c.provenance import build

def test_provenance_detects_interviewer_first_wording():
 s=Session(speakers=[Speaker('I',SpeakerRole.INTERVIEWER),Speaker('D',SpeakerRole.SUBJECT)],utterances=[Utterance('i',0,1,'I','You took the cash from drawer 2.'),Utterance('d',2,3,'D','I took the cash from drawer 2.')])
 _,facts=build(s,load_config(),[Claim(text='I took the cash from drawer 2.',atomic_propositions=['I took the cash from drawer 2.'],source_utterance_ids=['d'])],[],[],[])
 assert facts[0].interviewer_originated and facts[0].first_appearance_cluster=='I'


def test_provenance_filters_non_substantive_facts_and_sorts_originated_first():
 s=Session(speakers=[Speaker('I',SpeakerRole.INTERVIEWER),Speaker('D',SpeakerRole.SUBJECT)],utterances=[
  Utterance('i',0,1,'I','The log says payment 314 on the 18th.'), Utterance('d',2,3,'D','If the log says payment 314 on the 18th, I need records.'),
 ])
 claims=[Claim(text='test',atomic_propositions=['Okay.','Can I see the record?','If the log says payment 314 on the 18th, I need records.'],source_utterance_ids=['d'])]
 _,facts=build(s,load_config(),claims,[],[],[])
 assert len(facts)==1
 assert facts[0].statement.startswith('If the log') and facts[0].interviewer_originated
