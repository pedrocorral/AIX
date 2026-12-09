// The units of C# files as Roslyn sees them, one JSON line per file, for tests/benchmark/csharpstyle.py.
// A unit is a method, constructor, finaliser, operator, accessor or local function with a body, or an
// expression-bodied property or indexer. Per unit: the line of its name, its parameters, the branch count the
// kit calls cyclomatic (1 + if, loops, each case label and switch arm, catch, &&, ||, pattern and/or, ??, ??=, ?:)
// and the deepest block inside it.
// Of an `#if` both sides read the first branch.
// Usage: Units @list.txt   (one path per line)   |   Units --sonar SonarAnalyzer.CSharp.dll @list.txt   (Sonar.cs)   |   Units --edges @list.txt   (Edges.cs)
//        Units --calls @list.txt   (Calls.cs; the list of --edges)
//        Units --security SonarAnalyzer.CSharp.dll @list.txt   (Security.cs)
using System.Text.Json;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;

if (args[0] == "--sonar")
{
    await Sonar.Run(args[1], File.ReadAllLines(args[2].TrimStart('@')));
    return;
}

if (args[0] == "--security")
{
    await Security.Run(args[1], File.ReadAllLines(args[2].TrimStart('@')));
    return;
}

if (args[0] == "--calls")
{
    Calls.Run(File.ReadAllLines(args[1].TrimStart('@')));
    return;
}

if (args[0] == "--edges")
{
    Edges.Run(File.ReadAllLines(args[1].TrimStart('@')));
    return;
}

foreach (var path in File.ReadAllLines(args[0].TrimStart('@')))
{
    var text = Units.FirstBranch(File.ReadAllText(path));
    var root = CSharpSyntaxTree.ParseText(text).GetRoot();
    var units = root.DescendantNodes().Select(Units.Describe).Where(u => u is not null).ToList();
    var error = root.GetDiagnostics().FirstOrDefault(d => d.Severity == DiagnosticSeverity.Error)?.ToString() ?? "";
    Console.WriteLine(JsonSerializer.Serialize(new { file = path, error, units }));
}
