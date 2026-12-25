import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight, ArrowUpRight, ChevronDown, Clock3, MapPin, Search, SlidersHorizontal, Sparkles, Star, Utensils } from 'lucide-react';
import { api, explainError } from '../lib/api';
import { useSession } from '../lib/session';
import { dishPhotos, photoFor } from '../lib/food';
import { Alert, EmptyState, FoodPhoto, SectionHeading, Spinner } from '../components/Ui';

const priceBands = [1, 2, 3, 4, 5];

export function HomePage() {
  const { profile } = useSession();
  const [filters, setFilters] = useState({ city: profile?.city || '', cuisine: '', vegetarian: '', min_rating: '', min_price: '', max_price: '' });
  const [restaurants, setRestaurants] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [showFilters, setShowFilters] = useState(false);

  useEffect(() => { setFilters((current) => ({ ...current, city: profile?.city || current.city })); }, [profile?.city]);
  useEffect(() => { loadRestaurants(); }, []);

  async function loadRestaurants(nextFilters = filters) {
    setLoading(true);
    setError('');
    try { setRestaurants(await api.restaurants(nextFilters)); }
    catch (requestError) { setError(explainError(requestError)); }
    finally { setLoading(false); }
  }

  function update(key, value) { setFilters((current) => ({ ...current, [key]: value })); }
  function submit(event) { event.preventDefault(); loadRestaurants(filters); }
  function clearFilters() {
    const reset = { city: profile?.city || '', cuisine: '', vegetarian: '', min_rating: '', min_price: '', max_price: '' };
    setFilters(reset); loadRestaurants(reset);
  }

  return <div className="page-stack discover-page">
    <section className="discover-hero">
      <div className="discover-hero-copy">
        <span className="hero-kicker"><Sparkles size={14} /> A little inspiration, close to home</span>
        <h1>Good food,<br />right here in <span>{profile?.city || 'your city'}.</span></h1>
        <p>Explore neighborhood kitchens, discover a new favorite, or let Genie help with the craving.</p>
        <div className="discover-hero-actions">
          <Link to="/genie" className="button button-light">Ask Genie <ArrowRight size={16} /></Link>
          <a href="#discover-restaurants" className="discover-browse-link">Explore restaurants <ArrowUpRight size={15} /></a>
        </div>
      </div>
      <div className="hero-art" aria-hidden="true">
        <div className="hero-ring hero-ring-one" />
        <div className="hero-ring hero-ring-two" />
        <div className="hero-food-card">
          <img src={photoFor('discover-hero', dishPhotos)} alt="" />
          <span><Sparkles size={14} /> Something delicious awaits</span>
        </div>
        <div className="hero-float hero-float-rating"><Star size={14} fill="currentColor" /> Find a new favorite</div>
        <div className="hero-float hero-float-fresh"><MapPin size={14} /> Around {profile?.city || 'your city'}</div>
      </div>
      <div className="hero-glow" />
    </section>

    <section className="discovery-section" id="discover-restaurants">
      <SectionHeading
        eyebrow="Good things nearby"
        title="Find your kind of place"
        description="Search restaurants and menus around your city."
        action={
          <button
            className="filter-toggle"
            type="button"
            aria-expanded={showFilters}
            aria-controls="restaurant-filters"
            onClick={() => setShowFilters((value) => !value)}
          >
            <SlidersHorizontal size={16} /> Filters
            <ChevronDown size={15} className={showFilters ? 'rotate-chevron' : ''} />
          </button>
        }
      />

      <form className={`search-panel ${showFilters ? 'expanded' : ''}`} onSubmit={submit}>
        <label className="search-main">
          <Search size={18} />
          <input value={filters.city} onChange={(e) => update('city', e.target.value)} placeholder="Search by city" aria-label="City" />
          <span className="search-divider" />
          <input className="cuisine-search" value={filters.cuisine} onChange={(e) => update('cuisine', e.target.value)} placeholder="Cuisine" aria-label="Cuisine" />
          <button type="submit" className="search-submit">Search places</button>
        </label>
        <div className="filter-row" id="restaurant-filters">
          <label className="filter-select">
            <span>Vegetarian</span>
            <select value={filters.vegetarian} onChange={(e) => update('vegetarian', e.target.value)}>
              <option value="">Any options</option>
              <option value="true">Vegetarian options</option>
              <option value="false">No vegetarian options</option>
            </select>
          </label>
          <label className="filter-select">
            <span>Rating</span>
            <select value={filters.min_rating} onChange={(e) => update('min_rating', e.target.value)}>
              <option value="">Any rating</option>
              <option value="3.5">3.5 and up</option>
              <option value="4">4.0 and up</option>
              <option value="4.5">4.5 and up</option>
            </select>
          </label>
          <label className="filter-select">
            <span>Min. price band</span>
            <select value={filters.min_price} onChange={(e) => update('min_price', e.target.value)}>
              <option value="">Any</option>
              {priceBands.map((value) => <option key={value} value={value}>{value}</option>)}
            </select>
          </label>
          <label className="filter-select">
            <span>Max. price band</span>
            <select value={filters.max_price} onChange={(e) => update('max_price', e.target.value)}>
              <option value="">Any</option>
              {priceBands.map((value) => <option key={value} value={value}>{value}</option>)}
            </select>
          </label>
          <button type="button" className="clear-filters" onClick={clearFilters}>Clear all</button>
        </div>
        <p className="filter-note">Price bands are the restaurant’s 1–5 categories, not rupee amounts.</p>
      </form>

      <Alert>{error}</Alert>
      <div className="results-line">
        <p>{loading ? 'Finding places…' : `${restaurants.length} ${restaurants.length === 1 ? 'place' : 'places'} to explore`}</p>
        <span><MapPin size={14} /> {filters.city || 'Everywhere'}</span>
      </div>
      {loading ? <div className="loading-card"><Spinner label="Finding good food nearby" /></div> : restaurants.length === 0 ?
        <EmptyState icon={Search} title="No places matched just yet" action={<button className="button button-secondary" onClick={clearFilters}>Clear filters</button>}>Try another cuisine or relax a filter to see more neighborhood spots.</EmptyState> :
        <div className="restaurant-grid">{restaurants.map((restaurant) => <RestaurantCard key={restaurant.id} restaurant={restaurant} />)}</div>}
    </section>

    <section className="genie-banner discover-genie-banner">
      <div className="genie-banner-icon"><Sparkles size={23} /></div>
      <div>
        <span className="eyebrow">Not sure what you want?</span>
        <h2>Tell Genie the feeling. We’ll find the food.</h2>
        <p>Get ideas from real menus, shaped around what you love to eat.</p>
      </div>
      <Link className="button button-primary" to="/genie">Chat with Genie <ArrowRight size={16} /></Link>
    </section>
  </div>;
}

function RestaurantCard({ restaurant }) {
  return <article className="restaurant-card">
    <Link to={`/restaurant/${encodeURIComponent(restaurant.id)}`} className="restaurant-photo-link" aria-label={`View ${restaurant.name} menu`}>
      <FoodPhoto src={photoFor(restaurant.id)} alt={`${restaurant.cuisine} restaurant`} className="restaurant-photo" />
      <span className={`open-badge ${restaurant.is_open ? 'open' : 'closed'}`}><i />{restaurant.is_open ? 'Open now' : 'Closed'}</span>
      <span className="price-badge">Price band {restaurant.price_band}/5</span>
      <span className="restaurant-photo-arrow"><ArrowUpRight size={18} /></span>
    </Link>
    <div className="restaurant-card-body">
      <div className="restaurant-title-row"><div><h3>{restaurant.name}</h3><p>{restaurant.cuisine} <span>·</span> {restaurant.city}</p></div><span className="rating-pill"><Star size={13} fill="currentColor" /> {Number(restaurant.rating).toFixed(1)}</span></div>
      <p className="restaurant-description">{restaurant.description}</p>
      <div className="restaurant-card-footer">
        <span className="restaurant-hours"><Clock3 size={14} /> {restaurant.open_hours}</span>
        <Link to={`/restaurant/${encodeURIComponent(restaurant.id)}`} className="card-link">Restaurant details <ArrowRight size={14} /></Link>
      </div>
    </div>
  </article>;
}
