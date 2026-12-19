export const imageRegistry = {
  factory: '/images/factory.jpg',
  production: '/images/production.jpg',
  warehouse: '/images/warehouse.jpg',
  collaboration: '/images/collaboration.jpg',
  bearing: '/images/bearing.jpg',
  belt: '/images/belt.jpg',
  gear: '/images/gear.jpg',
  gearbox: '/images/gearbox.jpg',
  pump: '/images/pump.jpg',
  motor: '/images/motor.jpg',
  spareParts: '/images/spare-parts.jpg',
  inspection: '/images/inspection.jpg',
  maintenance: '/images/maintenance.jpg',
  inventory: '/images/inventory.jpg',
  delivery: '/images/delivery.jpg',
  packaging: '/images/packaging.jpg',
  engineer: '/images/engineer.jpg',
  repairShop: '/images/repair-shop.jpg',
}

export function partImageFor(model = '', name = '') {
  const value = `${model} ${name}`.toLowerCase()
  if (/bearing|br\d|620\d|roller/.test(value)) return imageRegistry.bearing
  if (/belt/.test(value)) return imageRegistry.belt
  if (/gearbox/.test(value)) return imageRegistry.gearbox
  if (/gear|sprocket/.test(value)) return imageRegistry.gear
  if (/pump|hydraulic/.test(value)) return imageRegistry.pump
  if (/motor|servo/.test(value)) return imageRegistry.motor
  return imageRegistry.spareParts
}
