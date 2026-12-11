'use strict';
const F = require('./fold.js');
const h = Math.SQRT1_2;
// fold the side of line p-q that contains point mv
function fold(m, mv, p, q, opts) {
  const c = (q[0]-p[0])*(mv[1]-p[1]) - (q[1]-p[1])*(mv[0]-p[0]);
  if (c > 0) [p, q] = [q, p];
  m.fold(p, q, opts);
}
// common base: printed side down, corners to centre, turn over, diamond, fold in half
function base(m) {
  m.turnOver('Положите лист печатью вниз');
  fold(m,[0,0],[0,0.5],[0.5,0],{label:'Сложите уголок к центру'});
  fold(m,[1,0],[0.5,0],[1,0.5],{label:'Второй уголок к центру'});
  fold(m,[1,1],[1,0.5],[0.5,1],{label:'Третий уголок к центру'});
  fold(m,[0,1],[0.5,1],[0,0.5],{label:'Четвёртый уголок к центру'});
  m.turnOver('Переверните');

  // blintzed square is a diamond: (0.5,0),(1,0.5),(0.5,1),(0,0.5)
  fold(m,[0.5,0.9],[0,0.5],[1,0.5],{label:'Сложите пополам: верх к низу'});
}
const MODELS = {
  // triangle after base: top edge y=0.5 from x=0..1, apex (0.5,0)
  cat(m) {
    base(m);
    fold(m,[0.02,0.49],[0.17,0.5],[0.40,0.05],{label:'Левый уголок вверх: ухо'});
    fold(m,[0.98,0.49],[0.83,0.5],[0.60,0.05],{label:'Правый уголок вверх: ухо'});
    fold(m,[0.5,0.02],[0,0.10],[1,0.10],{label:'Кончик назад: подбородок',dir:'mountain'});
  },
  fox(m) {
    base(m);
    fold(m,[0.02,0.49],[0.20,0.5],[0.42,0.04],{label:'Левый уголок вверх: ухо'});
    fold(m,[0.98,0.49],[0.80,0.5],[0.58,0.04],{label:'Правый уголок вверх: ухо'});
  },
  dog(m) {
    base(m);
    fold(m,[0.02,0.49],[0.22,0.5],[0.15,0.18],{label:'Левый уголок вниз: ухо'});
    fold(m,[0.98,0.49],[0.78,0.5],[0.85,0.18],{label:'Правый уголок вниз: ухо'});
    fold(m,[0.5,0.49],[0,0.44],[1,0.44],{label:'Верх назад',dir:'mountain'});
    fold(m,[0.5,0.01],[0,0.10],[1,0.10],{label:'Кончик вверх: нос',layers:'top'});
  },
  bear(m) {
    base(m);
    fold(m,[0.02,0.49],[0.17,0.5],[0.40,0.05],{label:'Левый уголок вверх: ухо'});
    fold(m,[0.98,0.49],[0.83,0.5],[0.60,0.05],{label:'Правый уголок вверх: ухо'});
    const tip = m.bounds()[3];
    fold(m,[0.5,tip-0.001],[0,tip-0.07],[1,tip-0.07],{label:'Кончики ушей назад',dir:'mountain'});
    fold(m,[0.5,0.02],[0,0.15],[1,0.15],{label:'Кончик назад',dir:'mountain'});
  },
  pig(m) {
    base(m);
    fold(m,[0.02,0.49],[0.25,0.5],[0.10,0.30],{label:'Левое ухо вниз'});
    fold(m,[0.98,0.49],[0.75,0.5],[0.90,0.30],{label:'Правое ухо вниз'});
    fold(m,[0.5,0.01],[0,0.16],[1,0.16],{label:'Кончик вверх',layers:'top'});
    fold(m,[0.5,0.30],[0,0.24],[1,0.24],{label:'Кончик вниз: пятачок',layers:'top'});
  },
};
module.exports = { MODELS, fold, base };
