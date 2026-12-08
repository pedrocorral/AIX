---
id: aix/languages/csharp
name: "C# Conventions"
description: "Use when writing or changing C#: .NET version floor, build and quality tools (analyzers, dotnet format, xUnit), nullability, async, errors, logging, NuGet. Decisions, not a tutorial."
applyTo: "**/*.cs,**/*.csproj,**/Directory.Build.props,**/Directory.Packages.props"
optional: true
---
# C# conventions

Decisions this codebase has made. Replace this file in your organisation layer to state yours.

## Version and features
- Floor: the `TargetFramework` of the project files; LTS only (.NET 8, .NET 10). `aix code style --modernise` reports code older than the floor.
- `<Nullable>enable</Nullable>` in every project; no `!` to silence a warning without a comment saying why the value is there.
- Use what the floor allows: records for values, `switch` expressions and patterns, file-scoped namespaces, primary constructors for plain injection, collection expressions, `required` members, raw string literals for text with quotes.
- `var` when the right side names the type; the type written when it does not.

## Toolchain (must pass before "done")
- `Directory.Build.props` at the root: `TreatWarningsAsErrors`, `AnalysisLevel` `latest-recommended`, `EnforceCodeStyleInBuild`; `.editorconfig` holds the style; `dotnet format --verify-no-changes` in CI.
- NuGet versions in one place (`Directory.Packages.props`), exact, never floating (`1.*`); `RestorePackagesWithLockFile` with `packages.lock.json` committed, so `aix code vulnerabilities --cve` and `aix code sbom` see the whole tree.
- `xUnit` with its own assertions (or Shouldly); NSubstitute only at boundaries; `Testcontainers` for anything that talks to a real service; `WebApplicationFactory` for endpoint tests; coverage threshold in CI (coverlet).
- No `Console.WriteLine` in product code; `ILogger<T>` with message templates (`"Order {OrderId} paid"`), never an interpolated string; no secrets or personal data in messages.

## Async
- `async` all the way: never `.Result`, `.Wait()` or `GetAwaiter().GetResult()`; `async void` only for event handlers.
- A `CancellationToken` on every public async method that does I/O, passed on to every call; `ConfigureAwait(false)` in libraries, not in ASP.NET Core application code.

## Errors
- The project's own exceptions for domain failures; `ArgumentNullException.ThrowIfNull` and guard clauses at the top; never `catch (Exception) { }`, never `throw ex;` (it loses the stack: `throw;`).
- External input is validated at the boundary (data annotations or FluentValidation on the request type); a domain type cannot hold an invalid state.
- `IDisposable` and `IAsyncDisposable` always under `using` / `await using`.

## Structure
- Folders and namespaces by domain, not by layer (`Shop.Orders`, not `Shop.Controllers`); the namespace matches the folder; one public type per file, the file named after it. `aix code graph --gate` enforces the direction between domains.
- Classes under 400 lines, methods under 60, at most 5 parameters (`aix code style`); constructor injection only, no service locator, no `static` mutable state.
- `sealed` and `internal` by default; public only what another project uses; values immutable (`record`, `init`, `IReadOnlyList<T>` returned).
- SQL always with parameters (`FromSqlInterpolated`, Dapper's parameter object, `AddWithValue`), never text built from a value (`aix code security`).
