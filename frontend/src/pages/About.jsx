import { Link } from "react-router-dom";

function About() {
  return (
    <main className="about-page">
      <header className="about-hero">
        <p className="eyebrow">Our story</p>
        <h1>Keeping craft close to life.</h1>
        <p>Kaarigar Hub exists to connect independent Indian artisans with people who value objects made with imagination, patience and care.</p>
      </header>
      <section className="about-editorial">
        <div><img src="https://images.unsplash.com/photo-1452860606245-08befc0ff44b?auto=format&fit=crop&w=1100&q=85" alt="Artisan shaping clay in a workshop" /></div>
        <div className="about-copy"><p className="eyebrow">Why we exist</p><h2>Every object deserves a maker.</h2><p>Behind every handmade piece is a person, a place and a practice. We built Kaarigar Hub to make those connections visible and valuable—helping customers discover original creations while supporting the livelihoods of independent makers.</p></div>
      </section>
      <section className="about-values">
        <article><p className="eyebrow">Our mission</p><h2>Bring meaningful craft to modern homes.</h2></article>
        <article><p className="eyebrow">Our vision</p><h2>A marketplace where handmade work thrives.</h2></article>
      </section>
      <section className="about-collage">
        <img src="https://images.unsplash.com/photo-1493106641515-6b5631de4bb9?auto=format&fit=crop&w=900&q=85" alt="Handmade ceramic pieces" />
        <img src="https://images.unsplash.com/photo-1506806732259-39c2d0268443?auto=format&fit=crop&w=900&q=85" alt="Artisan at work" />
        <img src="https://images.unsplash.com/photo-1617038220319-276d3cfab638?auto=format&fit=crop&w=900&q=85" alt="Handmade jewellery" />
      </section>
      <section className="promo-section about-cta"><div><p className="eyebrow">Join our community</p><h2>Choose thoughtfully.<br /><em>Create passionately.</em></h2></div><Link to="/register" className="btn btn-light">Join Kaarigar Hub</Link></section>
    </main>
  );
}

export default About;
