from evaluation.cost_analysis import monthly_cost, summarize, quality_gate


def row(arm, passed=True, complete=True):
    return dict(arm=arm,model='test',case='fines',repeat=0,passed=passed,
        latency_ms=100,known_tokens=1100,input_tokens=1000,billed_output_proxy=100,
        cost_usage_complete=complete,llm_calls=1)


def test_cost_projection():
    s=summarize([row('model_a')])['model_a']
    assert abs(monthly_cost(s,1,2,100,30)-3.6)<1e-9


def test_missing_usage_not_zero():
    s=summarize([row('model_a',complete=False)])['model_a']
    assert monthly_cost(s,1,2,100,30) is None


def test_quality_gate():
    assert quality_gate([row('model_a'),row('optimized')]) is True
    assert quality_gate([row('model_a'),row('optimized',False)]) is False
    assert quality_gate([row('model_a')]) is None
