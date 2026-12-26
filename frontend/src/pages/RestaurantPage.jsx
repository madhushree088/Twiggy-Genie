import { useEffect, useMemo, useState } from 'react';
import { Link, useOutletContext, useParams } from 'react-router-dom';
import {
  ArrowLeft, Check, Clock3, Flame, MapPin, Minus, Plus, Search, ShieldCheck, Sparkles, Star,
} from 'lucide-react';
import { Alert, EmptyState, SectionHeading, Spinner } from '../components/Ui';
import { api, explainError } from '../lib/api';
import { useSession } from '../lib/session';
import { isDishAllowed, money, photoFor, prettyAllergen } from '../lib/food';

const dishTypeLabels = {
  veg: 'Vegetarian',
  egg: 'Egg',
  eggetarian: 'Eggetarian',
  nonveg: 'Non-vegetarian',
};

function categoryLabel(type) {
  return dishTypeLabels[type] || type;
}

export function RestaurantPage() {
  const { restaurantId } = useParams();
  const { token, profile } = useSession();
  const { updateCart } = useOutletContext();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState('');
  const [search, setSearch] = useState('');
  const [category, setCategory] = useState('all');
  const [quantities, setQuantities] = useState({});

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError('');
    setMessage('');
    setSearch('');
    setCategory('all');
    setQuantities({});

    Promise.allSettled([
      api.menu(restaurantId),
      api.restaurants({}),
    ]).then(([menuResult, restaurantsResult]) => {
      if (!active) return;
      if (menuResult.status === 'rejected') {
        setError(explainError(menuResult.reason));
        setData(null);
        return;
      }

      const restaurant = restaurantsResult.status === 'fulfilled'
        ? restaurantsResult.value.find((item) => item.id === restaurantId) || null
        : null;
      setData({ ...menuResult.value, restaurant });
      if (restaurantsResult.status === 'rejected') {
        setError(explainError(restaurantsResult.reason));
      } else if (!restaurant) {
        setError('Restaurant details are unavailable.');
      }
    }).finally(() => {
      if (active) setLoading(false);
    });

    return () => { active = false; };
  }, [restaurantId]);

  async function add(dish) {
    const quantity = quantities[dish.id] || 1;
    setBusy(dish.id);
    setMessage('');
    setError('');
    try {
      const updatedCart = await api.addCartItem(token, dish.id, quantity);
      updateCart(updatedCart);
      setMessage(`${quantity} × ${dish.name} added to your cart.`);
      setQuantities((current) => ({ ...current, [dish.id]: 1 }));
    } catch (requestError) {
      setError(explainError(requestError));
    } finally {
      setBusy('');
    }
  }

  function changeQuantity(dishId, change) {
    setQuantities((current) => ({
      ...current,
      [dishId]: Math.max(1, Math.min(99, (current[dishId] || 1) + change)),
    }));
  }

  const dishes = data?.dishes || [];
  const categories = useMemo(
    () => [...new Set(dishes.map((dish) => dish.veg_type).filter(Boolean))],
    [dishes],
  );
  const filteredDishes = dishes.filter((dish) => {
    const matchesCategory = category === 'all' || dish.veg_type === category;
    const query = search.trim().toLocaleLowerCase();
    const searchable = `${dish.name} ${(dish.allergens || []).join(' ')} ${dish.veg_type || ''}`.toLocaleLowerCase();
    return matchesCategory && (!query || searchable.includes(query));
  });

  if (loading) return <div className="loading-card"><Spinner label="Loading the menu" /></div>;
  if (!data) return <div className="page-stack"><Alert>{error || 'Restaurant menu could not be loaded.'}</Alert><Link className="button button-secondary" to="/home"><ArrowLeft size={16} /> Back to discovery</Link></div>;

  const restaurant = data.restaurant;

  return <div className="page-stack restaurant-page">
    <Link to="/home" className="back-link restaurant-back-link"><ArrowLeft size={16} /> Back to discovery</Link>

    <section className="restaurant-detail-hero">
      <img src={photoFor(data.restaurant_id)} alt="" />
      <div className="restaurant-detail-scrim" />
      <div className="restaurant-detail-copy">
        <div className="restaurant-header-topline">
          <span className="hero-kicker"><Sparkles size={14} /> The menu</span>
          {restaurant && <span className={`restaurant-open-status ${restaurant.is_open ? 'is-open' : 'is-closed'}`}>
            <i />{restaurant.is_open ? 'Open now' : 'Closed'}
          </span>}
        </div>
        <h1>{data.restaurant_name}</h1>
        {restaurant && <div className="restaurant-header-details">
          <span>{restaurant.cuisine}</span>
          {restaurant.rating != null && <span className="restaurant-header-rating"><Star size={14} fill="currentColor" /> {Number(restaurant.rating).toFixed(1)}</span>}
          {restaurant.price_band != null && <span>Price band {restaurant.price_band}/5</span>}
          {restaurant.city && <span><MapPin size={14} /> {restaurant.city}</span>}
          {restaurant.open_hours && <span><Clock3 size={14} /> {restaurant.open_hours}</span>}
        </div>}
        <p>Explore dishes that fit your preferences. The backend checks your profile again when adding items.</p>
      </div>
    </section>

    <Alert>{error}</Alert>
    <Alert tone="success">{message}</Alert>

    <section className="menu-section">
      <div className="menu-heading">
        <SectionHeading
          eyebrow="Made for your table"
          title="Explore the menu"
          description={`${dishes.length} ${dishes.length === 1 ? 'dish' : 'dishes'} from this kitchen`}
        />
        <div className="diet-note"><ShieldCheck size={18} /><span>Your {profile.diet} profile and saved allergens are respected.</span></div>
      </div>

      {dishes.length > 0 && <>
        <div className="menu-toolbar">
          <label className="menu-search">
            <Search size={18} />
            <input
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Search dishes or allergens"
              aria-label="Search dishes or allergens"
            />
            {search && <button type="button" onClick={() => setSearch('')} aria-label="Clear dish search">×</button>}
          </label>
          <span className="menu-result-count">{filteredDishes.length} shown</span>
        </div>

        <div className="menu-categories" aria-label="Filter menu by dish type">
          <button type="button" className={category === 'all' ? 'is-active' : ''} aria-pressed={category === 'all'} onClick={() => setCategory('all')}>
            All dishes <span>{dishes.length}</span>
          </button>
          {categories.map((type) => {
            const count = dishes.filter((dish) => dish.veg_type === type).length;
            return <button
              type="button"
              key={type}
              className={category === type ? 'is-active' : ''}
              aria-pressed={category === type}
              onClick={() => setCategory(type)}
            >
              {categoryLabel(type)} <span>{count}</span>
            </button>;
          })}
        </div>
      </>}

      {dishes.length === 0
        ? <EmptyState title="No menu items available">Please check back later.</EmptyState>
        : filteredDishes.length === 0
          ? <EmptyState title="No dishes match your search" action={<button className="button button-secondary" type="button" onClick={() => { setSearch(''); setCategory('all'); }}>Clear menu filters</button>}>Try another dish name or menu category.</EmptyState>
          : <div className="dish-grid">{filteredDishes.map((dish) => {
            const allowed = isDishAllowed(dish, profile);
            const quantity = quantities[dish.id] || 1;
            const hasRating = dish.rating != null && Number.isFinite(Number(dish.rating));
            return <article className={`dish-card ${allowed ? '' : 'dish-card-muted'}`} key={dish.id}>
              <div className="dish-card-top">
                <img src={photoFor(dish.id)} alt="" loading="lazy" />
                <span className={`veg-mark ${dish.veg_type}`} title={categoryLabel(dish.veg_type)} aria-label={categoryLabel(dish.veg_type)}><i /></span>
                {hasRating && <span className="dish-rating"><Star size={13} fill="currentColor" /> {Number(dish.rating).toFixed(1)}</span>}
                <span className="dish-price">{money(dish.price)}</span>
              </div>
              <div className="dish-card-content">
                <div className="dish-title-line">
                  <h3>{dish.name}</h3>
                  <span className="dish-type-label">{categoryLabel(dish.veg_type)}</span>
                </div>
                <div className="dish-meta">
                  <span><Flame size={14} /> Spice {dish.spice_level}/5</span>
                  {dish.prep_minutes != null && <span><Clock3 size={14} /> {dish.prep_minutes} min</span>}
                </div>
                <div className="dish-food-notes">
                  <span className={`jain-label ${dish.jain_friendly ? 'is-jain' : 'not-jain'}`}>
                    {dish.jain_friendly ? <Check size={12} /> : null}
                    {dish.jain_friendly ? 'Jain friendly' : 'Not Jain-friendly'}
                  </span>
                  <div className="dish-tags">
                    {dish.allergens?.length
                      ? dish.allergens.map((allergen) => <span key={allergen}>Contains {prettyAllergen(allergen)}</span>)
                      : <span>No allergens listed</span>}
                  </div>
                </div>
                {!allowed && <p className="dish-blocked">Does not match your saved diet or allergen settings.</p>}
                <div className="dish-card-actions">
                  <div className="dish-quantity" aria-label={`Quantity for ${dish.name}`}>
                    <button type="button" disabled={!allowed || Boolean(busy) || quantity <= 1} onClick={() => changeQuantity(dish.id, -1)} aria-label={`Decrease ${dish.name} quantity`}><Minus size={15} /></button>
                    <span aria-live="polite">{quantity}</span>
                    <button type="button" disabled={!allowed || Boolean(busy) || quantity >= 99} onClick={() => changeQuantity(dish.id, 1)} aria-label={`Increase ${dish.name} quantity`}><Plus size={15} /></button>
                  </div>
                  <button disabled={!allowed || Boolean(busy)} className={`button ${allowed ? 'button-primary' : 'button-disabled'}`} onClick={() => add(dish)}>
                    {busy === dish.id ? <Clock3 size={15} /> : allowed ? <Plus size={16} /> : <Check size={16} />}
                    {busy === dish.id ? 'Adding…' : allowed ? 'Add to cart' : 'Not suitable'}
                  </button>
                </div>
              </div>
            </article>;
          })}</div>}
    </section>

    <p className="data-note">Food photos are illustrative. Dish names, prices, dietary labels, allergens and preparation details come from the menu API.</p>
  </div>;
}
