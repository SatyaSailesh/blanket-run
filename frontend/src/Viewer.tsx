export function InventoryPhoto() {
  return <figure className="inventory-photo">
    <img src={import.meta.env.BASE_URL + 'inventory-relief.png'} width="1254" height="1254"
      loading="lazy" decoding="async" alt="A winter blanket handoff beside cardboard boxes and stacks of folded black blankets"/>
    <figcaption>Illustrative winter relief scene</figcaption>
  </figure>
}
