from app.risk import summarise


def f(key, points):
    return {'id': key, 'points': points, 'max_points': 4, 'status': 'available'}


def test_ground_shape_and_old_floods_alone_never_raise_risk():
    assert summarise([f('rain24', 0), f('rain5d', 0), f('terrain', 2), f('history', 1)])['level'] == 'low'
    for trigger in ('rain5d', 'river', 'reports'):
        assert summarise([f('rain24', 0), f(trigger, 1), f('terrain', 2)])['level'] == 'moderate'
