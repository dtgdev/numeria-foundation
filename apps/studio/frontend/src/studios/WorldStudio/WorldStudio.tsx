import type { CanonEntity } from "../../api";

import {
  Badge,
  Button,
  Card,
} from "../../components/ui";

import {
  useStudio,
} from "../../hooks";

import WorldMap from "./WorldMap";

import {
  resolveLocationChronicle,
  resolveLocationIllustration,
  resolveLocationProfile,
} from "./locationAtlas";

import "./WorldStudio.css";

interface WorldStudioProps {
  onCreateRegion: () => void;
}

export default function WorldStudio({
  onCreateRegion,
}: WorldStudioProps) {
  const {
    worlds,
    regions,
    entities,
    selectedId,
    selectEntity,
    setActiveSection,
  } = useStudio();

  // v4.34.0 -- "The Living Mathematical World": Locations as
  // first-class destinations. Everything shown is governed Canon
  // (identity blocks) or derived from the real graph (scenes set
  // there, books traveling through, residents, connections).
  const livingPlaces = entities
    .filter((entity) => entity.type === "Location")
    .sort((a, b) => a.id.localeCompare(b.id));

  const world = worlds[0] ?? null;

  function readText(
    entity: CanonEntity | null,
    key: string,
    fallback: string,
  ): string {
    const value = entity?.data[key];

    return typeof value === "string" &&
      value.trim()
      ? value
      : fallback;
  }

  function getRegionDomain(
    region: CanonEntity,
  ): string {
    const domain = region.data.domain;

    if (
      domain &&
      typeof domain === "object" &&
      "name" in domain &&
      typeof domain.name === "string"
    ) {
      return domain.name;
    }

    return "Mathematical Region";
  }

  function getRegionAtmosphere(
    region: CanonEntity,
  ): string[] {
    const visualIdentity =
      region.data.visual_identity;

    if (
      !visualIdentity ||
      typeof visualIdentity !== "object" ||
      !("atmosphere" in visualIdentity) ||
      !Array.isArray(
        visualIdentity.atmosphere,
      )
    ) {
      return [];
    }

    return visualIdentity.atmosphere
      .filter(
        (
          value,
        ): value is string =>
          typeof value === "string",
      )
      .slice(0, 4);
  }

  function getRegionLandmarks(
    region: CanonEntity,
  ): string[] {
    const visualIdentity =
      region.data.visual_identity;

    if (
      !visualIdentity ||
      typeof visualIdentity !== "object" ||
      !("landmarks" in visualIdentity) ||
      !Array.isArray(
        visualIdentity.landmarks,
      )
    ) {
      return [];
    }

    return visualIdentity.landmarks
      .filter(
        (
          value,
        ): value is string =>
          typeof value === "string",
      )
      .slice(0, 3);
  }

  return (
    <div className="world-studio">
      <section className="world-studio-hero">
        <div className="world-studio-orb">
          <div className="world-studio-orb-core">
            🌍
          </div>

          <span className="world-studio-orbit world-studio-orbit-one" />
          <span className="world-studio-orbit world-studio-orbit-two" />
        </div>

        <div className="world-studio-hero-content">
          <Badge tone="brand">
            Living Mathematical Universe
          </Badge>

          <h2>
            {world?.name ?? "Numeria"}
          </h2>

          <p>
            {readText(
              world,
              "summary",
              "A living educational universe where mathematical ideas become characters, places, stories, discoveries, and adventures.",
            )}
          </p>

          <div className="world-studio-hero-metrics">
            <div>
              <strong>
                {regions.length}
              </strong>

              <span>Canonical Regions</span>
            </div>

            <div>
              <strong>
                {world ? "1" : "0"}
              </strong>

              <span>Living World</span>
            </div>

            <div>
              <strong>Genesis</strong>

              <span>Current Era</span>
            </div>
          </div>
        </div>
      </section>

      <section className="world-studio-section">
        <div className="world-studio-section-heading">
          <div>
            <p className="world-studio-eyebrow">
              EXPLORE NUMERIA
            </p>

            <h3>Canonical Regions</h3>

            <p>
              Every region gives mathematical
              ideas a memorable place to live,
              change, and become part of a story.
            </p>
          </div>

          <Button onClick={onCreateRegion}>
            + Create Region
          </Button>
        </div>

        <div className="world-studio-region-grid">
          {regions.map((region, index) => {
            const selected =
              selectedId === region.id;

            const landmarks =
              getRegionLandmarks(region);

            const atmosphere =
              getRegionAtmosphere(region);

            return (
              <button
                key={region.id}
                type="button"
                className={[
                  "world-region-card",
                  selected
                    ? "selected"
                    : "",
                ]
                  .filter(Boolean)
                  .join(" ")}
                onClick={() =>
                  selectEntity(region.id)
                }
              >
                <div className="world-region-visual">
                  <span>
                    {index % 4 === 0
                      ? "🌲"
                      : index % 4 === 1
                        ? "🌄"
                        : index % 4 === 2
                          ? "🏰"
                          : "🌊"}
                  </span>
                </div>

                <div className="world-region-content">
                  <div className="world-region-heading">
                    <Badge
                      tone={
                        selected
                          ? "brand"
                          : "neutral"
                      }
                    >
                      {getRegionDomain(region)}
                    </Badge>

                    {selected && (
                      <span className="world-region-selected">
                        Selected
                      </span>
                    )}
                  </div>

                  <h4>{region.name}</h4>

                  <p>
                    {readText(
                      region,
                      "summary",
                      "A canonical territory within Numeria.",
                    )}
                  </p>

                  {atmosphere.length > 0 && (
                    <div className="world-region-tags">
                      {atmosphere.map(
                        (item) => (
                          <span key={item}>
                            {item}
                          </span>
                        ),
                      )}
                    </div>
                  )}

                  {landmarks.length > 0 && (
                    <div className="world-region-landmarks">
                      <strong>
                        Landmarks
                      </strong>

                      <ul>
                        {landmarks.map(
                          (landmark) => (
                            <li key={landmark}>
                              {landmark}
                            </li>
                          ),
                        )}
                      </ul>
                    </div>
                  )}

                  <small>{region.id}</small>
                </div>
              </button>
            );
          })}

          {regions.length === 0 && (
            <Card
              title="The World Is Waiting"
              description="Create the first canonical region inside Numeria."
            >
              <Button onClick={onCreateRegion}>
                Create the First Region
              </Button>
            </Card>
          )}
        </div>
      </section>

      {livingPlaces.length > 0 && (
        <section className="world-studio-section">
          <div className="world-studio-section-heading">
            <div>
              <p className="world-studio-eyebrow">
                THE MATHEMATICAL ATLAS
              </p>

              <h3>Living Locations</h3>

              <p>
                Every place in Numeria exists to teach something.
                Choose a destination to read its story, its landmark,
                its history, and who lives there.
              </p>
            </div>
          </div>

          <div className="world-atlas-grid">
            {livingPlaces.map((place) => {
              const profile = resolveLocationProfile(place);
              const chronicle = resolveLocationChronicle(place, entities);
              const illustration = resolveLocationIllustration(
                place,
                entities,
              );
              const selected = selectedId === place.id;

              return (
                <button
                  key={place.id}
                  type="button"
                  className={[
                    "world-atlas-card",
                    selected ? "selected" : "",
                  ]
                    .filter(Boolean)
                    .join(" ")}
                  onClick={() => selectEntity(place.id)}
                >
                  {illustration ? (
                    <img
                      className="world-atlas-card-image"
                      src={illustration}
                      alt=""
                    />
                  ) : (
                    <div
                      className="world-atlas-card-emblem"
                      aria-hidden="true"
                    >
                      {profile?.landmarkName ?? place.name}
                    </div>
                  )}

                  <div className="world-atlas-card-body">
                    <h4>{place.name}</h4>

                    {profile?.subtitle && (
                      <p className="world-atlas-card-subtitle">
                        {profile.subtitle}
                      </p>
                    )}

                    {profile?.storyHook && (
                      <p className="world-atlas-card-hook">
                        {profile.storyHook}
                      </p>
                    )}

                    <div className="world-atlas-card-tags">
                      {profile?.concepts.map((concept) => (
                        <span key={concept}>{concept}</span>
                      ))}
                    </div>

                    <small>
                      {chronicle.residents.length > 0 &&
                        `Home of ${chronicle.residents[0].name}`}
                      {chronicle.scenesHere.length > 0 &&
                        ` · ${chronicle.scenesHere.length} ${
                          chronicle.scenesHere.length === 1
                            ? "story scene"
                            : "story scenes"
                        } set here`}
                    </small>
                  </div>
                </button>
              );
            })}
          </div>

          {livingPlaces
            .filter((place) => selectedId === place.id)
            .map((place) => {
              const profile = resolveLocationProfile(place);
              const chronicle = resolveLocationChronicle(place, entities);
              if (!profile) return null;

              return (
                <article key={place.id} className="world-place-detail">
                  {profile.greeting && (
                    <blockquote className="world-place-greeting">
                      “{profile.greeting}”
                      <cite>-- {place.name}</cite>
                    </blockquote>
                  )}

                  <div className="world-place-detail-grid">
                    {profile.educationalMeaning && (
                      <div className="world-place-detail-block">
                        <h5>What lives here</h5>
                        <p>{profile.educationalMeaning}</p>
                      </div>
                    )}

                    {profile.landmarkName && (
                      <div className="world-place-detail-block">
                        <h5>Landmark · {profile.landmarkName}</h5>
                        <p>{profile.landmarkMeaning}</p>
                      </div>
                    )}

                    {profile.founding && (
                      <div className="world-place-detail-block">
                        <h5>Founding</h5>
                        <p>{profile.founding}</p>
                      </div>
                    )}

                    {profile.legend && (
                      <div className="world-place-detail-block">
                        <h5>Legend</h5>
                        <p>{profile.legend}</p>
                      </div>
                    )}
                  </div>

                  {(profile.moods.length > 0 ||
                    profile.lighting ||
                    profile.sounds.length > 0) && (
                    <div className="world-place-atmosphere">
                      <h5>Atmosphere</h5>
                      <div className="world-atlas-card-tags">
                        {profile.moods.map((mood) => (
                          <span key={mood}>{mood}</span>
                        ))}
                      </div>
                      {profile.lighting && <p>{profile.lighting}</p>}
                      {profile.sounds.length > 0 && (
                        <p className="world-place-sounds">
                          {profile.sounds.join(" · ")}
                        </p>
                      )}
                    </div>
                  )}

                  <div className="world-place-links">
                    {chronicle.residents.length > 0 && (
                      <div>
                        <h5>Residents</h5>
                        <div className="world-place-chip-row">
                          {chronicle.residents.map((resident) => (
                            <button
                              key={resident.id}
                              type="button"
                              onClick={() => {
                                selectEntity(resident.id);
                                setActiveSection("characters");
                              }}
                            >
                              {resident.name}
                            </button>
                          ))}
                        </div>
                      </div>
                    )}

                    {chronicle.booksHere.length > 0 && (
                      <div>
                        <h5>Adventures set here</h5>
                        <div className="world-place-chip-row">
                          {chronicle.booksHere.map((book) => (
                            <button
                              key={book.id}
                              type="button"
                              onClick={() => {
                                selectEntity(book.id);
                                setActiveSection("books");
                              }}
                            >
                              {book.name}
                            </button>
                          ))}
                        </div>
                      </div>
                    )}

                    {chronicle.connected.length > 0 && (
                      <div>
                        <h5>Connected places</h5>
                        <div className="world-place-chip-row">
                          {chronicle.connected.map((neighbor) => (
                            <button
                              key={neighbor.id}
                              type="button"
                              onClick={() => selectEntity(neighbor.id)}
                            >
                              {neighbor.name}
                            </button>
                          ))}
                        </div>
                      </div>
                    )}
                  </div>
                </article>
              );
            })}
        </section>
      )}

      <WorldMap
        world={world}
        regions={regions}
        selectedId={selectedId}
        onSelect={selectEntity}
      />
    </div>
  );
}
