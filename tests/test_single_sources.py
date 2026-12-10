"""One source for each fact the scripts share: the code extensions and language names (codefiles.EXT), the folders no
tool reads (codefiles.GENERATED_DIRS, SKIP), the agents' files (agents.AGENTS). A script that writes its own copy of
one of these lists fails here, whichever list it copies; the shared walkers behave as their callers expect."""
import ast, sys, tempfile, unittest
from pathlib import Path

from helpers import KIT

SCRIPTS = KIT / ".aix" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import codefiles, securityrules, yamlmini  # noqa: E402


def string_literals(f: Path):
    """(line, values) of every tuple, list or set literal of three or more strings in a script."""
    for n in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
        if isinstance(n, (ast.Tuple, ast.List, ast.Set)) and len(n.elts) >= 3:
            vals = [e.value for e in n.elts if isinstance(e, ast.Constant) and isinstance(e.value, str)]
            if len(vals) == len(n.elts):
                yield n.lineno, set(vals)


class OneCopy(unittest.TestCase):
    def copies(self, known: set, owner: str) -> list:
        """Literals made only of `known` values, outside the module that owns them."""
        return [f"{f.name}:{line} {sorted(vals)}" for f in sorted(SCRIPTS.glob("*.py")) if f.name != owner
                for line, vals in string_literals(f) if vals <= known]

    def test_code_extensions_are_written_once(self):
        self.assertEqual(self.copies(set(codefiles.EXT), "codefiles.py"), [], "use codefiles.EXT or codefiles.suffixes(lang)")

    def test_skipped_folders_are_written_once(self):
        self.assertEqual(self.copies(codefiles.SKIP, "codefiles.py"), [], "use codefiles.GENERATED_DIRS or codefiles.SKIP")

    def test_agent_files_are_written_once(self):
        import agents
        known = {p for a in agents.AGENTS.values() for p in [a["skills"], *a["pointers"], *a["rendered"]] if p}
        self.assertEqual(self.copies(known, "agents.py"), [], "derive it from agents.AGENTS")

    def test_front_matter_is_found_in_one_place(self):
        found = [f"{f.name}:{n}" for f in sorted(SCRIPTS.glob("*.py")) if f.name != "yamlmini.py"
                 for n, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1) if '"\\n---"' in line]
        self.assertEqual(found, [], "use yamlmini.split_front_matter / front_matter_of")

    def test_one_name_per_language(self):
        self.assertLessEqual(set(securityrules.LANG.values()), set(codefiles.EXT.values()))
        self.assertLessEqual(set(codefiles.EXT.items()), set(securityrules.LANG.items()))


class SharedWalkers(unittest.TestCase):
    def test_front_matter_blocks(self):
        text = "---\nid: X-1\ndescription: >\n  folded\n  into one\nnotes: |\n  kept\n  apart\nblock: true\n---\n\nbody\n"
        head, body = yamlmini.split_front_matter(text)
        self.assertEqual(body, "body\n")
        fm = yamlmini.parse_yaml(head)
        self.assertEqual((fm["id"], fm["description"], fm["notes"], fm["block"]), ("X-1", "folded into one", "kept\napart\n", True))
        self.assertEqual(yamlmini.split_front_matter("no head\n"), ("", "no head\n"))
        self.assertEqual(yamlmini.parse_yaml("d: C# and F#  # a comment\n"), {"d": "C# and F#"})

    def test_files_of_a_language_from_a_folder_or_a_file(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            for name in ("a.py", "b.ts", "c.tsx", "node_modules/x.js", "d.java"):
                (root / name).parent.mkdir(parents=True, exist_ok=True); (root / name).write_text("x\n", encoding="utf-8")
            self.assertEqual([f.name for f in codefiles.files_of([root], "js")], ["b.ts", "c.tsx"])
            self.assertEqual([f.name for f in codefiles.files_of([root / "a.py"], "python")], ["a.py"])
            self.assertEqual(codefiles.files_of([root / "a.py"], "java"), [])

    def test_first_finding_per_row_file_and_line(self):
        a, b, c = ("R1", "CWE", "t", "f.py", 3, "first"), ("R1", "CWE", "t", "f.py", 3, "again"), ("R2", "CWE", "t", "f.py", 3, "other row")
        self.assertEqual(securityrules.first_per_line([a, b, c]), [a, c])


if __name__ == "__main__":
    unittest.main()
