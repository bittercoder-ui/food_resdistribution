from utils.geo import haversine_distance


def test_same_location_distance_is_zero():
    """Distance between identical coordinates should be 0."""
    dist = haversine_distance(3.1390, 101.6869, 3.1390, 101.6869)
    assert dist == 0.0


def test_kuala_lumpur_tower_to_petronas_towers():
    """KL Tower to Petronas Towers is roughly 1.4 km."""
    kl_tower = (3.1475, 101.7003)
    petronas = (3.1537, 101.7101)
    dist = haversine_distance(*kl_tower, *petronas)
    assert 1.0 < dist < 2.0


def test_new_york_to_los_angeles():
    """NYC to LAX is roughly 3935 km (great-circle)."""
    nyc = (40.7128, -74.0060)
    lax = (34.0522, -118.2437)
    dist = haversine_distance(*nyc, *lax)
    assert 3900 < dist < 3970


def test_distance_is_symmetric():
    """Distance from A to B should equal distance from B to A."""
    a = (3.1390, 101.6869)
    b = (3.1410, 101.6900)
    assert haversine_distance(*a, *b) == haversine_distance(*b, *a)


def test_antipodal_points():
    """Two antipodal points are roughly 20015 km apart (half Earth's circumference)."""
    dist = haversine_distance(0.0, 0.0, 0.0, 180.0)
    assert 19900 < dist < 20100


if __name__ == "__main__":
    test_same_location_distance_is_zero()
    print("same-location distance is zero")
    test_kuala_lumpur_tower_to_petronas_towers()
    print("KL Tower to Petronas Towers ~1.4 km")
    test_new_york_to_los_angeles()
    print("NYC to LAX ~3935 km")
    test_distance_is_symmetric()
    print("distance is symmetric")
    test_antipodal_points()
    print("antipodal points ~20015 km")
    print("\nAll geo tests passed!")