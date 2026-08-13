from p2c.claims import extract
from p2c.config import load_config
from p2c.models import Session, Speaker, SpeakerRole, SubjectResponse, SubjectResponseLabel, Utterance

def test_claims_preserve_negation_and_conditional():
    session=Session(speakers=[Speaker('D',SpeakerRole.SUBJECT)],utterances=[Utterance('u',0,1000,'D','I did not take $340 if the log says otherwise.')])
    responses=[SubjectResponse(utterance_id='u',labels=[SubjectResponseLabel.DENIAL],verbatim_quote=session.utterances[0].text)]
    claim=extract(session,load_config(),responses)[0]
    assert 'not' in claim.atomic_propositions[0] and 'if the log says otherwise' in claim.atomic_propositions[0]
    assert any('340' in x for x in claim.required_evidence)


def test_claims_exclude_questions_and_bare_acknowledgments_but_keep_conditional():
    session=Session(speakers=[Speaker('D',SpeakerRole.SUBJECT)],utterances=[
        Utterance('q',0,1000,'D','Okay. Can I see whatever it is you are looking at?'),
        Utterance('c',1001,2000,'D',"I guess if that's what the log says. Okay. If you say so."),
    ])
    responses=[
        SubjectResponse(utterance_id='q',labels=[SubjectResponseLabel.DIRECT_ANSWER],verbatim_quote=session.utterances[0].text),
        SubjectResponse(utterance_id='c',labels=[SubjectResponseLabel.QUALIFIED_AGREEMENT],verbatim_quote=session.utterances[1].text),
    ]
    claims=extract(session,load_config(),responses)
    assert len(claims)==1
    assert claims[0].atomic_propositions==["I guess if that's what the log says."]
