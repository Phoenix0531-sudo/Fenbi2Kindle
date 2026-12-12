TRANSITIONS = {'IDLE': 'SELECTING', 'SELECTING': 'PRACTICE_READY',
               'PRACTICE_READY': 'ANSWERING', 'ANSWERING': 'SYNCING',
               'SYNCING': 'SUBMITTED', 'SUBMITTED': 'ANALYZING'}


def advance(session, target):
    if TRANSITIONS.get(session['state']) != target:
        raise ValueError('练习状态异常')
    return dict(session, state=target)
