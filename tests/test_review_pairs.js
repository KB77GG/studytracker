'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const {range,verdict,quotedLine} = require('../static/js/review_pairs.js');

test('word and two endpoints select exactly the requested text in both directions',()=>{
  const s = "We’d like to re-open the book, if possible.";
  assert.equal(range(s,0,0),'We’d');
  assert.equal(range(s,3,5),'re-open the book');
  assert.equal(range(s,6,4),'the book, if');
  assert.equal(range(s,12,4),'');
});

test('no answer key means self-comparison, never a grade',()=>{
  assert.equal(verdict('','at no cost'),'incomplete');
  assert.equal(verdict('No cost','no cost'),'same');
  assert.equal(verdict('free','at no cost'),'manual');
  const pair={cue:'Free',phrase:'at no cost'};
  assert.equal(verdict('free','at  no cost',pair),'match');
  assert.equal(verdict('free','without charge',pair),'compare');
});

test('only one literal long explanation quote can provide a manual reading hint',()=>{
  const text='we will open the gates at midday';
  const line='Guide: Now '+text+'.';
  assert.equal(quotedLine([line,'The other gate.'],'解释：“'+text+'”。'),line);
  assert.equal(quotedLine([line,line],text),null);
  assert.equal(quotedLine([line],'gates at midday'),null);
  assert.equal(quotedLine([line],'we will close the gates at midday'),null);
});

test('different terms and word forms are never automatically accepted by stemming',()=>{
  const pair={cue:'car park',phrase:'parking space'};
  assert.equal(verdict('car park','parking spaces',pair),'compare');
  assert.equal(verdict('park','parking space',pair),'compare');
  assert.equal(verdict('parking space','car park',pair),'compare');
});
