from seu_crazyweek.cli import build_parser


def test_parser_supports_wizard_and_commands():
    parser = build_parser()
    assert parser.parse_args([]).command is None
    assert parser.parse_args(["auth"]).command == "auth"
    assert parser.parse_args(["courses", "--query", "机器人"]).query == "机器人"
    assert parser.parse_args(["lessons", "159915"]).tecl_id == 159915
    args = parser.parse_args(["run", "--tecl-id", "159915", "100", "--allow-asr"])
    assert args.course_id == 100
    assert args.allow_asr is True
