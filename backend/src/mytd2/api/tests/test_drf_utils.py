from django.test import TestCase

from utils.drf.parsers import convert_camel_case_string_to_snake_case


class DRFCamelCaseToJsonParsingTestCase(TestCase):
    def test_camel_case_to_snake_case_parser(self):
        self.assertEqual(convert_camel_case_string_to_snake_case("same"), "same")
        self.assertEqual(
            convert_camel_case_string_to_snake_case("must_be_same"), "must_be_same"
        )
        self.assertEqual(
            convert_camel_case_string_to_snake_case("mustBeConverted"),
            "must_be_converted",
        )
        self.assertEqual(
            convert_camel_case_string_to_snake_case("relation__variable"),
            "relation__variable",
        )
        self.assertEqual(
            convert_camel_case_string_to_snake_case("relation__variableName"),
            "relation__variable_name",
        )
        self.assertEqual(
            convert_camel_case_string_to_snake_case("relationName__variableName"),
            "relation_name__variable_name",
        )
        self.assertEqual(
            convert_camel_case_string_to_snake_case("relation_name__variableName"),
            "relation_name__variable_name",
        )
        self.assertEqual(
            convert_camel_case_string_to_snake_case("-orderingField"), "_ordering_field"
        )
        self.assertEqual(
            convert_camel_case_string_to_snake_case(
                "-orderingField", persist_leading_hyphen=True
            ),
            "-ordering_field",
        )
        self.assertEqual(
            convert_camel_case_string_to_snake_case(
                "-complexRelation__orderingField__subField", persist_leading_hyphen=True
            ),
            "-complex_relation__ordering_field__sub_field",
        )
        self.assertEqual(
            convert_camel_case_string_to_snake_case(
                "frontendRelation.variableName", expand_periods=False
            ),
            "frontend_relation.variable_name",
        )
        self.assertEqual(
            convert_camel_case_string_to_snake_case(
                "frontendRelation.variableName", expand_periods=True
            ),
            "frontend_relation__variable_name",
        )
