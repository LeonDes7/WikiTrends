const names = {
  video_games: "Video Games",
  anime_and_manga: "Anime and Manga",
  movies: "Movies",
  television: "Television",
  technology: "Technology",
  artificial_intelligence: "Artificial Intelligence",
  programming_languages: "Programming Languages",
  companies: "Companies",
  music: "Music",
  sports: "Sports",
  science: "Science",
  education: "Education",
  public_figures: "Public Figures",
  historical_events: "Historical Events",
};
export const categories = Object.entries(names).map(([key, displayName]) => ({
  key,
  displayName,
  slug: key.replaceAll("_", "-"),
}));
export const categoryByKey = (key: string) => categories.find((c) => c.key === key);
export const categoryBySlug = (slug: string) => categories.find((c) => c.slug === slug);
export const categoryHref = (key: string) => {
  const c = categoryByKey(key);
  return c ? "/categories/" + c.slug + "/" : "/categories/";
};
export const topicHref = (slug: string) => "/topics/" + slug + "/";
