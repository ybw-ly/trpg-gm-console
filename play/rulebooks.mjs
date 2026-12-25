// 规则书注册表（v1）：页面、骰盘、检定、播种与 ModuleDoc 共用这一份定义。
export const rulebooks = {
  mother: {
    id: 'mother', name: '母舰 1E', version: '1E', mode: 'mother',
    diceMethods: [
      {id: 'mother', label: '属性 / 豁免', dice: '1D100', success: 'roll < target && roll < 90', edge: '优势/劣势各掷两组，取有利/不利一组'},
      {id: 'panic', label: '惊恐检定', dice: '1D20', success: 'roll > pressure'},
    ],
    checkRules: {success: 'strictLessThanTarget', critical: 'sameDigitsOr00', fumble: '90to99', stressOnFail: 1, panic: 'd20 > pressure'},
    sheetSchema: [
      {key: 'strength', label: '力量', group: 'attribute'}, {key: 'speed', label: '速度', group: 'attribute'},
      {key: 'intellect', label: '智力', group: 'attribute'}, {key: 'combat', label: '战斗', group: 'attribute'},
      {key: 'sanity', label: '理智', group: 'save'}, {key: 'fear', label: '恐惧', group: 'save'}, {key: 'body', label: '身体', group: 'save'},
    ],
    hint: 'D100 严格小于目标；90 以上失败；双数关键；失败 +1 压力；惊恐 1D20 严格大于压力',
  },
  coc: {
    id: 'coc', name: 'COC 7版', version: '7e', mode: 'coc',
    diceMethods: [
      {id: 'coc', label: '技能检定', dice: '1D100', success: 'roll <= skill（困难=半值，极难=五分之一）', edge: '奖励/惩罚骰各掷 1+|bonus| 个十位'},
    ],
    checkRules: {success: 'lessOrEqualSkill', difficulty: ['normal', 'hard', 'extreme'], critical: '01或≤五分之一', fumble: '100或目标<50时96+'},
    sheetSchema: [
      {key: 'str', label: '力量'}, {key: 'con', label: '体质'}, {key: 'siz', label: '体型'}, {key: 'dex', label: '敏捷'},
      {key: 'app', label: '外貌'}, {key: 'int', label: '智力'}, {key: 'pow', label: '意志'}, {key: 'edu', label: '教育'},
    ],
    hint: 'D100 技能检定；普通/困难/极难；奖励/惩罚骰',
  },
  daggerheart: {
    id: 'daggerheart', name: '匕首之心', version: '1.5', mode: 'daggerheart',
    diceMethods: [
      {id: 'duality', label: '二元骰', dice: '2D12（希望 + 恐惧）', success: 'hope + fear + modifier >= difficulty', edge: '同点=大成功'},
    ],
    checkRules: {success: 'totalGteDifficulty', critical: 'hopeEqualsFear', hopeOnHopeHigher: 1, fearOnFearHigher: 1},
    sheetSchema: [
      {key: 'agility', label: '敏捷'}, {key: 'strength', label: '力量'}, {key: 'finesse', label: '灵巧'},
      {key: 'instinct', label: '本能'}, {key: 'presence', label: '风度'}, {key: 'knowledge', label: '知识'},
      {key: 'evasion', label: '闪避'}, {key: 'hope', label: '希望'}, {key: 'fear', label: '恐惧'}, {key: 'armor', label: '护甲'},
    ],
    hint: '希望 D12 + 恐惧 D12 + 调整值 vs 难度；双数大成功；希望>恐惧得希望，反之得恐惧',
  },
  dnd: {
    id: 'dnd', name: '龙金之劫 / D&D 5e', version: '5e', mode: 'dnd',
    diceMethods: [
      {id: 'd20', label: 'D20 检定', dice: '1D20', success: 'roll + modifier >= DC', edge: '优势/劣势取高/低'},
    ],
    checkRules: {success: 'totalGteDC', critical: 'nat20', fumble: 'nat1', advantage: '2d20kh1', disadvantage: '2d20kl1'},
    sheetSchema: [
      {key: 'str', label: '力量'}, {key: 'dex', label: '敏捷'}, {key: 'con', label: '体质'},
      {key: 'int', label: '智力'}, {key: 'wis', label: '感知'}, {key: 'cha', label: '魅力'},
      {key: 'ac', label: '护甲'}, {key: 'hp', label: '生命'}, {key: 'prof', label: '熟练'},
    ],
    hint: 'D20 + 调整值 ≥ DC；优势/劣势；20 大成功，1 大失败',
  },
  insane: {
    id: 'insane', name: 'inSANe', version: '大判', mode: 'insane',
    diceMethods: [
      {id: '2d6', label: '2D6 判定', dice: '2D6', success: '2d6 + modifier >= target（默认 5 + 距离）', edge: '特技代用按距离加目标'},
    ],
    checkRules: {success: 'totalGteTarget', defaultTarget: 5, distancePenalty: 1},
    sheetSchema: [
      {key: 'life', label: '生命力'}, {key: 'cool', label: '正气度'}, {key: 'madness', label: '狂气'}, {key: 'trauma', label: '创伤'},
    ],
    hint: '2D6 + 修正 ≥ 目标（默认 5，距离每格 +1）',
  },
}

export const rulebookList = Object.values(rulebooks)
export const systems = Object.fromEntries(rulebookList.map(r => [r.id, {id: r.id, label: r.name, mode: r.mode, hint: r.hint}]))
