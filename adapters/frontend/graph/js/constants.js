globalThis.GRAPH_DEFAULTS = {
    nodeBaseSize: 4,
    nodeLinkScale: 1.4,
    linkBaseLength: 120,
    linkScoreMultiplier: 2,
    linkErrorExponent: 1,
    repulsionStrength: 0.5,
    repulsionRadius: 160,
    collisionStrength: 0.5,
    rigidity: { main: 0.2, secondary: 0.1, extra: 0.02 },
    opacity: { main: 0.8, secondary: 0.35, extra: 0.12 },
    maxLinkLength: 900,
    minNodeRadius: 1.5,
    hideLongLinks: true,
    hideSmallNodes: true,
    buoyancy: 0.5,
    velocityDecay: 0.25,
    maxVelocity: 40,
    areaPerNode: 40000,
    dampingEnabled: true,
    clampEnabled: true,
    freezeEnabled: true,
    collisionsEnabled: true,
    show: { main: true, secondary: true, extra: false },
};

globalThis.GRAPH_LINK_TYPES = ["main", "secondary", "extra"];

globalThis.GRAPH_STORAGE_PREFIX = "graph5_";
