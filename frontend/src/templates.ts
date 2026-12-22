/** Starting points for the knowledge base. Text is split into searchable chunks one sentence or line at a time, so each line
 *  should be a complete fact that makes sense on its own. Replace the examples; delete lines that do not apply. */

export const LISTING_GUIDE = `Delete what does not apply. One fact per line, each a full sentence, so the assistant can quote it.

Overview: A bright two-bedroom corner apartment on the third floor with a south-facing balcony.
Parking: One covered space is included. Street parking is free with a resident permit.
Pets: Cats and dogs under 40 lb are allowed with a $300 deposit and $35 monthly pet rent.
Utilities: Water and trash are included in the rent. Tenants pay electricity, gas and internet.
Laundry: In-unit washer and dryer.
Heating and cooling: Central air and gas heating.
Lease: 12-month lease. A security deposit of one month's rent is required.
Fees: Application fee is $50 per adult. There is no broker fee.
Move-in: Available from 1 February. Earlier move-in can be discussed.
HOA: The monthly HOA fee is $320 and covers the gym, roof deck and building insurance.
Taxes: Annual property tax is about $4,100.
Schools: Zoned for Elm Park Elementary and Central High School.
Transit: The 7 bus stops at the corner. The light-rail station is a 9-minute walk.
Neighbourhood: Cafes, a grocery store and a park are within a 5-minute walk.
Noise: The unit faces the courtyard, away from the main road.
Accessibility: Elevator building with step-free entry.
Viewing: Private viewings run 30 minutes. The agent meets you in the lobby.`;

export const DOC_TEMPLATES: Record<string, { kind: string; title: string; body: string }> = {
  faq: {
    kind: "FAQ", title: "Frequently asked questions",
    body: `Q: How do I book a viewing? A: Tell us which home you like and when suits you, and the team confirms a time.
Q: Is there a fee to view a home? A: No. Viewings are free.
Q: What documents do I need to apply? A: Photo ID, proof of income (recent pay stubs or an offer letter) and a previous landlord reference.
Q: How long does an application take? A: Most decisions are made within two business days.
Q: Can I bring someone with me? A: Yes. Please tell us how many people are coming.
Q: What if I need to cancel a viewing? A: Message us at least a few hours ahead and we will free the slot.
Q: Do you accept housing vouchers? A: Yes, on homes where the owner participates. Ask us about a specific home.
Q: Can I rent or buy without visiting? A: Video tours can be arranged on request.`,
  },
  policy: {
    kind: "POLICY", title: "Rental policies",
    body: `Application fee: $50 per adult, non-refundable.
Security deposit: One month's rent, returned within 30 days of move-out minus any documented damage.
Income requirement: Monthly income of at least three times the rent.
Credit: A credit score of 620 or above is preferred. Lower scores may need a co-signer.
Pets: Pets are allowed on most homes with a deposit. Each listing states its own pet rules.
Smoking: Smoking is not allowed inside any home.
Subletting: Subletting needs written approval from the owner.
Early termination: Ending a lease early costs two months' rent unless a replacement tenant is found.
Maintenance: Urgent repairs are handled within 24 hours. Routine repairs within five business days.
Rent payment: Rent is due on the 1st by bank transfer or online portal. A late fee applies after the 5th.`,
  },
  neighborhood: {
    kind: "NEIGHBORHOOD", title: "Neighbourhood guide: Hyde Park",
    body: `Character: Hyde Park is a quiet, tree-lined area with older houses and low-rise apartments.
Getting around: Most errands are walkable. A bus runs to downtown every 10 minutes.
Food: There are a dozen cafes and restaurants on the main street and a farmers market on Saturdays.
Parks: The 20-acre neighbourhood park has a playground, dog area and running trail.
Schools: Public elementary and middle schools are within a mile. A private school is nearby.
Safety: Residents describe it as calm. Ask us for local crime statistics if useful.
Typical prices: Two-bedroom rents are usually between $1,900 and $2,600 a month.
Commute: Downtown is about 15 minutes by car and 25 minutes by bus.`,
  },
};
