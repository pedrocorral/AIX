namespace Shop.Orders;

/// <summary>What the shop does with orders.</summary>
public class OrderService(IOrderStore repository)
{
    /// <summary>The order, or null when nothing has that id.</summary>
    public Order? Find(int id) => id > 0 ? repository.Load(id) : null;

    /// <summary>The tier an order's total puts it in.</summary>
    public string Tier(Order order) => order.Total switch
    {
        >= 1000m => "gold",
        >= 100m => "silver",
        _ => "standard",
    };

    /// <summary>What a discount code takes off an order.</summary>
    public decimal Discount(Order order, string? code)
    {
        if (string.IsNullOrEmpty(code))
        {
            return 0;
        }
        decimal Rate(string tier) => tier == "gold" ? 0.2m : 0.1m;
        return order.Total * Rate(Tier(order));
    }
}
