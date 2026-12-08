namespace Shop.Orders;

/// <summary>Where orders are kept.</summary>
public interface IOrderStore
{
    Order? Load(int id);

    void Save(Order order);
}
