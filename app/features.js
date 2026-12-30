// Registry déclaratif des panneaux de fonctions mécaniques.
// Le branchement (clic → featureCommand → panel.open) vit dans main.js.
//
// Chaque entrée décrit un panneau « ouvrir → éditer → aperçu → OK ».
// build(v, ctx) rend { op, params } ou null (aperçu éteint, OK bloqué).
//
// Les entrées et leurs aides vivent par famille dans features/ : ce
// fichier les rassemble dans le même ordre et ré-exporte les aides
// publiques (des plugins importent dressup et hasSelection d'ici).

import { VOLUMES } from "./features/volumes.js";
import { HABILLAGE } from "./features/habillage.js";
import { REPETITIONS } from "./features/repetitions.js";
import { COMBINER } from "./features/combiner.js";
import { CORPS } from "./features/corps.js";
import { FACES } from "./features/faces.js";
import { SURFACES } from "./features/surfaces.js";
import { NOEUDS } from "./features/noeuds.js";

export {
  availableSketches,
  bodyZoneRow,
  dressup,
  edgeAtRank, edgePick,
  hasSelection,
  NO_SKETCH_AVAILABLE,
  resolveProfileSketch,
} from "./features/commun.js";
export {
  bodyChoiceGroups,
  bodyChoiceValues,
  checkedContours,
  contourLabel,
  contourRows,
  cutGroups,
  cutParams,
  extrudeBuild,
  extrudeEditInitial,
  extrudeEditProblem,
  extrudeEditValues,
  extrudeGroups,
  extrudeInvalid,
  extrudeMergeProblem,
  hasFreeSketch,
  holeEditInitial,
  holeEditValues,
  holeGroups,
  holeParams,
  holePositionValues,
  holePositions,
  holePositionsPick,
  holePositionsRow,
  holeProblem,
  holeSamePlane, holeSamePosition,
  loftEndGroups,
  loftEnds,
  loftGuideGroup,
  loftGuides,
  loftOptionRows,
  loftOptionValues,
  loftProfilesPick,
  loftProfilesValues,
  mergeGroups,
  mergeParams,
  mergeProblem,
  revolutionAxisOptions,
  defaultRevolutionAxis,
  revolutionCreationParams,
  revolutionEditValues,
  revolutionGroups,
  revolutionProblem,
  revolvedLeaveProblem,
  thinEditInitial,
  ribBuild,
  ribEditValues,
  ribGroups,
  sweepEditValues,
  sweepOptionGroups,
  sweepProfileRows,
  sweepProblem,
  sweptPick,
  textEditValues,
  textRows,
} from "./features/volumes.js";
export {
  chamferCreationParams,
  chamferEditValues,
  chamferFieldValue,
  chamferProblem,
  chamferRows,
  draftEditGroups,
  draftBuild,
  draftEditValues,
  draftGroups,
  draftFacesValues,
  dressupPick,
  dressupPickValues,
  filletEditRows,
  filletEditValues,
  filletRadii,
  shellBuild,
  shellEditGroups,
  shellEditValues,
  shellFacesPick,
  shellFacesValues,
  vertexChamferDistances,
  vertexChamferEditValues,
  vertexChamferPick,
  vertexChamferPointValues,
  vertexChamferRow,
  vertexChamferRows,
} from "./features/habillage.js";
export {
  BODY_PATTERN_TYPES,
  linearSecondDirection,
  patternDirectionParams,
  patternDirectionRows,
  patternEditGroups,
  skipGroup,
  skippedRanks,
  patternEditValues,
  patternFeaturesGroup,
  patternFeaturesParams,
  patternFeaturesPick,
  patternFeaturesValues,
  sketchPatternBuild,
  tableOffsetsGroup,
  tableOffsetsValues,
  tablePatternBuild,
  patternSourcesPick,
  patternSourcesValues,
} from "./features/repetitions.js";
export {
  repeatFeaturesRow, repeatFeaturesValues, repeatModeRow, repeatModeValues,
} from "./features/noeuds.js";
export {
  REMOVE_BODIES_NOTE, removalCandidates, removalItem, removalMatch,
  removeBodiesGroups, removeBodiesParams,
  COMBINE_TYPES, combineEditOptions, combineEditValues,
} from "./features/combiner.js";
export {
  BODIES_MISSING, BODY_OP_ICONS, bodyOpBodiesValues, bodyOpEditGroups,
  bodyOpEditValues, bodyOpEditZone, bodyOpProblem,
} from "./features/corps.js";
export {
  moveFaceEditValues, moveFaceGroups, moveFaceProblem, moveFaceZone,
} from "./features/faces.js";
export {
  boundaryParam,
  cutOptionValues,
  deleteFacesBuild,
  deleteFacesParams,
  extendParams,
  extendPick,
  extendTargetValues,
  filletEdgesPick,
  filletEdgesValues,
  flattenEditValues,
  freeformEditValues,
  freeformParams,
  helixCurveEditValues,
  helixCurveRows,
  intersectionEditValues,
  midParams,
  ownSketchPick,
  planarEditValues,
  projectEditValues,
  projectTargetPick,
  contourPick,
  contourValues,
  deletedFacesPick,
  deletedFacesValues,
  midEditValues,
  replaceFaceValues,
  sewEditValues,
  shapePick,
  splitEditValues,
  surfaceFacePick,
  untrimEditValues,
  signedEditValues,
  sourceEditValues,
  surfaceCutParams,
  surfaceFilletParams,
  surfacePick,
  trimEditValues,
  trimKeepPick,
  trimParams,
} from "./features/surfaces.js";

export const FEATURES = [
  ...VOLUMES,
  ...HABILLAGE,
  ...FACES,
  ...REPETITIONS,
  ...COMBINER,
  ...CORPS,
  ...SURFACES,
  ...NOEUDS,
];
