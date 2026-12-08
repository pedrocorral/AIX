namespace Shop.Orders;

public partial class OrderRepository
{
    private readonly List<string> _audit = new();

    public IReadOnlyList<string> Audit => _audit;

    private void Note(string what)
    {
        _audit.Add(what.Trim());
    }
}
