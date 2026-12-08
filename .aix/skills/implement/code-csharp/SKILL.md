---
name: implement-code-csharp
description: Implement, refactor or review C# (.NET, ASP.NET Core) with nullable types, async with cancellation, explicit errors, layering and the readability limits; use for any C# change outside tests.
---
# implement-code-csharp

Reading budget: `.aix/meta-docs/stacks/dotnet/aspnet-core.md`, `conventions/readability.md`, `architecture/layering.md`; `aix code style FILE` on the touched file.

## Procedure
1. Place the code in its layer (`architecture-structure-project` decides); no `DbContext`, driver or HTTP client type outside an adapter; the namespace matches the folder.
2. Nullable on: no `!` without a comment; `ArgumentNullException.ThrowIfNull` at a public boundary; records for values, `sealed` and `internal` unless another project needs the type.
3. Async all the way: a `CancellationToken` in and passed on; never `.Result` or `.Wait()`; `await using` for what is disposable.
4. Errors: throw the domain exception; never `catch (Exception) { }`, `throw;` not `throw ex;`; log once at the boundary with `ILogger<T>` and a message template, never secrets.
5. Input: request types validated at the boundary; SQL with parameters only; nothing from a request into `Process.Start`, a file path or `Redirect` unchecked (`aix code security FILE`, `aix code vulnerabilities --taint`).
6. Functions under the limits (`aix code style FILE:FUNC` after writing): guard clauses, one job, ≤ 5 parameters (a record for more); `switch` expressions and patterns where `aix code style` says `modernise`.
7. Dependencies one-directional (`aix code graph --gate`); a new NuGet package goes in `Directory.Packages.props` with an exact version, and the lock file is updated.
8. `dotnet build` with warnings as errors, `dotnet format --verify-no-changes`, `dotnet test`; tests for the change (`testing-write-unit-tests`).

## Outputs
Code with `@implements` markers, a clean build and green tests, no style finding over a limit.
