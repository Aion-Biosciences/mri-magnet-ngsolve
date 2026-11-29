"""Round-trip assertions allowing only the documented generated identity."""
import copy


def assert_saved_conditions(test, before, response, restored):
    test.assertEqual(restored, response['project'])
    test.assertTrue(restored['name'])
    test.assertEqual(restored['name'], restored['metadata']['condition_identity']['title'])
    test.assertEqual(restored['metadata']['original_label'],
                     before.get('metadata', {}).get('original_label', before['name']))
    original, loaded = copy.deepcopy(before), copy.deepcopy(restored)
    for project in (original, loaded):
        project.pop('name')
        metadata = project.setdefault('metadata', {})
        for key in ('original_label', 'user_label', 'condition_identity'):
            metadata.pop(key, None)
    # Geometry, constraints, all recipes, material laws, and unrelated metadata
    # must survive exactly; only the explicit naming metadata may differ.
    test.assertEqual(loaded, original)
