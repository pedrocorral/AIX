namespace Shop.Orders;

/// <summary>Orders kept in memory.</summary>
public partial class OrderRepository : IOrderStore
{
    private readonly Dictionary<int, Order> _orders = new() { [1] = new Order(1, "first") };

    public Order? Load(int id) => _orders.TryGetValue(id, out var order) ? order : null;

    public void Save(Order order)
    {
        _orders[order.Id] = order;
        Note($"saved {order.Id}");
    }
}
