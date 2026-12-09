/** Product identity, in one place. */
export const BRAND = {
  name: 'INDIQ',
  tagline: 'India, Decoded.',
  description: "Explore India's public data through interactive maps, regional analytics and datasets, with the source of every number.",
  /** Source repository. Update this if the GitHub repository is renamed. */
  repoUrl: 'https://github.com/AkshanshChandra/civicpulse',
} as const

/**
 * The person behind INDIQ, shown on the landing page and in the footer.
 * Empty fields are not shown: fill in role, bio and links to publish them. Keep personal email and phone out;
 * use a site address such as hello@indiq.co.in once mail forwarding is set up.
 */
export const CREATOR = {
  name: 'Akshansh Chandra',
  /** Square portrait in frontend/public (shown round). Leave empty to show initials. */
  photo: '/people/akshansh-chandra.jpg',
  role: '',
  bio: '',
  email: '',
  links: {
    github: 'https://github.com/AkshanshChandra',
    linkedin: '',
    website: '',
    x: '',
  },
} as const
