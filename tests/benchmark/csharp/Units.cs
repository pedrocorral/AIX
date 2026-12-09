// The units of one C# file as Roslyn's syntax tree has them (see Program.cs), and the rewriting that makes Roslyn
// read the first branch of every `#if`, as the kit does.
using System.Text.RegularExpressions;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using Microsoft.CodeAnalysis.CSharp.Syntax;

internal static class Units
{
    private static readonly HashSet<SyntaxKind> Branches =
    [
        SyntaxKind.IfStatement, SyntaxKind.ForStatement, SyntaxKind.ForEachStatement, SyntaxKind.ForEachVariableStatement,
        SyntaxKind.WhileStatement, SyntaxKind.DoStatement, SyntaxKind.CaseSwitchLabel, SyntaxKind.CasePatternSwitchLabel,
        SyntaxKind.SwitchExpressionArm, SyntaxKind.CatchClause, SyntaxKind.LogicalAndExpression, SyntaxKind.LogicalOrExpression,
        SyntaxKind.AndPattern, SyntaxKind.OrPattern,
        SyntaxKind.CoalesceExpression, SyntaxKind.CoalesceAssignmentExpression, SyntaxKind.ConditionalExpression,
    ];

    /// <summary>Every conditional takes its first branch, as the kit reads it: `#if X` is `#if true`, `#elif Y` is `#elif false`.</summary>
    public static string FirstBranch(string text)
    {
        text = Regex.Replace(text, @"^([ \t]*#[ \t]*)if\b[^\r\n]*", "$1if true", RegexOptions.Multiline);
        return Regex.Replace(text, @"^([ \t]*#[ \t]*)elif\b[^\r\n]*", "$1elif false", RegexOptions.Multiline);
    }

    /// <summary>The line of the name of the unit a node declares, or null when it declares none.</summary>
    public static int? Line(SyntaxNode node)
    {
        var (name, body, _) = Parts(node);
        return body is null ? null : name.GetLocation().GetLineSpan().StartLinePosition.Line + 1;
    }

    /// <summary>The unit a node declares, or null when it declares none (no body, or not a member).</summary>
    public static object? Describe(SyntaxNode node)
    {
        var (name, body, parameters) = Parts(node);
        if (body is null)
        {
            return null;
        }
        return new
        {
            line = name.GetLocation().GetLineSpan().StartLinePosition.Line + 1,
            name = name.Text,
            kind = node.Kind().ToString(),
            parameters,
            cyclomatic = 1 + Inside(body).Count(n => Branches.Contains(n.Kind())),
            nesting = Depth(body, 0),
        };
    }

    private static (SyntaxToken name, SyntaxNode? body, int parameters) Parts(SyntaxNode node) => node switch
    {
        BaseMethodDeclarationSyntax m => (Name(m), Body(m.Body, m.ExpressionBody), m.ParameterList.Parameters.Count),
        AccessorDeclarationSyntax a => (a.Keyword, Body(a.Body, a.ExpressionBody), 0),
        LocalFunctionStatementSyntax f => (f.Identifier, Body(f.Body, f.ExpressionBody), f.ParameterList.Parameters.Count),
        PropertyDeclarationSyntax p => (p.Identifier, p.ExpressionBody, 0),
        IndexerDeclarationSyntax i => (i.ThisKeyword, i.ExpressionBody, 0),
        _ => (default, null, 0),
    };

    private static SyntaxToken Name(BaseMethodDeclarationSyntax member) => member switch
    {
        MethodDeclarationSyntax m => m.Identifier,
        ConstructorDeclarationSyntax c => c.Identifier,
        DestructorDeclarationSyntax d => d.Identifier,
        OperatorDeclarationSyntax o => o.OperatorKeyword,
        ConversionOperatorDeclarationSyntax o => o.OperatorKeyword,
        _ => default,
    };

    private static SyntaxNode? Body(BlockSyntax? block, ArrowExpressionClauseSyntax? arrow) => block is null ? arrow : block;

    /// <summary>The nodes of a body, a nested local function left out: it is a unit of its own.</summary>
    private static IEnumerable<SyntaxNode> Inside(SyntaxNode body) =>
        body.DescendantNodes(n => n is not LocalFunctionStatementSyntax);

    /// <summary>The deepest block below a node, the body itself being level 0; a switch statement's braces count.</summary>
    private static int Depth(SyntaxNode node, int level)
    {
        var deepest = level;
        foreach (var child in node.ChildNodes().Where(c => c is not LocalFunctionStatementSyntax))
        {
            var opens = child is BlockSyntax or SwitchStatementSyntax;
            deepest = Math.Max(deepest, Depth(child, level + (opens ? 1 : 0)));
        }
        return deepest;
    }
}
