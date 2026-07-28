import re
from lxml import etree

from src.core.procesaCatalogo_Fase1 import (
    assign_item_to_page,
    compute_item_rect_in_spread,
    compute_page_rect_in_spread,
    extract_and_assign_spread_items,
)


def _build_spread_xml(page_left_name: str, page_right_name: str, with_group: bool = False) -> etree.Element:
    group_block = """
    <Group Self=\"g1\" ItemTransform=\"1 0 0 1 8 0\" GeometricBounds=\"-10 -10 10 10\">
      <Rectangle Self=\"r_group\" ItemTransform=\"1 0 0 1 4 0\" GeometricBounds=\"-4 -4 4 4\">
        <Link LinkResourceURI=\"file://CAT/GRP_00_00_001.eps\"/>
      </Rectangle>
    </Group>
    """ if with_group else ""

    xml = f"""
    <Spread>
      <Page Name=\"{page_left_name}\" ItemTransform=\"1 0 0 1 -50 0\" GeometricBounds=\"-100 -50 100 50\"/>
      <Page Name=\"{page_right_name}\" ItemTransform=\"1 0 0 1 50 0\" GeometricBounds=\"-100 -50 100 50\"/>

      <Rectangle Self=\"r_left\" ItemTransform=\"1 0 0 1 -6 0\" GeometricBounds=\"-5 -5 5 5\">
        <Link LinkResourceURI=\"file://CAT/ABDEF_00_00_001.eps\"/>
      </Rectangle>

      <Rectangle Self=\"r_right\" ItemTransform=\"1 0 0 1 18 0\" GeometricBounds=\"-5 -5 5 5\">
        <Link LinkResourceURI=\"file://CAT/1234_00_00_001.eps\"/>
      </Rectangle>

      {group_block}
    </Spread>
    """
    return etree.fromstring(xml.encode("utf-8"))


def _naive_point_assignment_counts(spread_xml: etree.Element):
    pages = list(spread_xml.findall('.//Page'))
    rects = []
    for page in pages:
        tx = float(page.get('ItemTransform').split()[4])
        b = [float(x) for x in page.get('GeometricBounds').split()]
        width = b[3] - b[1]
        height = b[2] - b[0]
        rects.append((tx, 0.0, tx + width, height))

    margin_left = 250.0
    margin_right = 250.0

    counts = [0, 0]
    for rect in spread_xml.findall('.//Rectangle'):
        tx = float(rect.get('ItemTransform').split()[4])
        ty = float(rect.get('ItemTransform').split()[5])
        for i, (x_min, y_min, x_max, y_max) in enumerate(rects):
            if (x_min - margin_left) <= tx <= (x_max + margin_right) and (y_min - 400) <= ty <= (y_max + 400):
                counts[i] += len(rect.findall('.//Link'))
    return counts


def test_compute_page_rect_uses_bounds_origin():
    spread_xml = _build_spread_xml("20", "21")
    pages = spread_xml.findall('.//Page')

    left_rect = compute_page_rect_in_spread(pages[0])
    right_rect = compute_page_rect_in_spread(pages[1])

    assert left_rect == (-100.0, -100.0, 0.0, 100.0)
    assert right_rect == (0.0, -100.0, 100.0, 100.0)


def test_two_spreads_no_cross_page_bleed_and_no_duplicates():
    spread1 = _build_spread_xml("20", "21", with_group=False)
    spread2 = _build_spread_xml("22", "23", with_group=True)

    for spread in [spread1, spread2]:
        page_contexts = []
        for idx, page in enumerate(spread.findall('.//Page')):
            page_contexts.append({
                'page_index': idx,
                'page_elem': page,
                'page_name': page.get('Name'),
                'page_rect': compute_page_rect_in_spread(page),
            })

        result = extract_and_assign_spread_items(
            spread_xml=spread,
            stories_data={},
            page_contexts=page_contexts,
            is_master_spread=False,
        )

        left_graphics = result['graphics_by_page'][0]
        right_graphics = result['graphics_by_page'][1]

        left_uris = {g['link_uri'] for g in left_graphics}
        right_uris = {g['link_uri'] for g in right_graphics}

        duplicated = left_uris.intersection(right_uris)
        duplicated_non_ambiguous = []
        for uri in duplicated:
            instances = [g for g in (left_graphics + right_graphics) if g['link_uri'] == uri]
            if not all(g.get('ambiguous', False) for g in instances):
                duplicated_non_ambiguous.append(uri)

        assert not duplicated_non_ambiguous

        for graphic in left_graphics + right_graphics:
            assert graphic['overlap_ratio'] > 0.0
            assert graphic['assigned_page'] in {"20", "21", "22", "23"}


def test_before_after_counts_reduce_spine_duplication():
    spread = _build_spread_xml("30", "31", with_group=False)

    before_counts = _naive_point_assignment_counts(spread)

    page_contexts = []
    for idx, page in enumerate(spread.findall('.//Page')):
        page_contexts.append({
            'page_index': idx,
            'page_elem': page,
            'page_name': page.get('Name'),
            'page_rect': compute_page_rect_in_spread(page),
        })

    result = extract_and_assign_spread_items(
        spread_xml=spread,
        stories_data={},
        page_contexts=page_contexts,
        is_master_spread=False,
    )

    after_counts = [
        len(result['graphics_by_page'][0]),
        len(result['graphics_by_page'][1]),
    ]

    assert sum(before_counts) >= sum(after_counts)

    left_has_platform = any(
        re.search(r'/ABDEF_\d{2}_\d{2}_\d{3}\.eps$', g['link_uri'])
        for g in result['graphics_by_page'][0]
    )
    right_has_platform = any(
        re.search(r'/ABDEF_\d{2}_\d{2}_\d{3}\.eps$', g['link_uri'])
        for g in result['graphics_by_page'][1]
    )

    assert left_has_platform
    assert not right_has_platform


def test_assign_item_tiebreak_near_spine_goes_by_centroid_side():
    spread = _build_spread_xml("40", "41", with_group=False)
    pages = spread.findall('.//Page')

    page_contexts = [
        {
            'page_index': idx,
            'page_elem': page,
            'page_name': page.get('Name'),
            'page_rect': compute_page_rect_in_spread(page),
        }
        for idx, page in enumerate(pages)
    ]
    sorted_pages = sorted(page_contexts, key=lambda p: p['page_rect'][0])
    spine_x = (sorted_pages[0]['page_rect'][2] + sorted_pages[1]['page_rect'][0]) / 2.0

    near_spine_rect = (-2.0, -5.0, 2.0, 5.0)
    assignment = assign_item_to_page(
        item_rect=near_spine_rect,
        page_contexts=page_contexts,
        sorted_pages=sorted_pages,
        spine_x=spine_x,
    )

    assert assignment is not None
    assert assignment['assigned_page_name'] == '40'
