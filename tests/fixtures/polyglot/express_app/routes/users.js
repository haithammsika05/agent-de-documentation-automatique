const express = require('express');
const router = express.Router();

const users = new Map();

/**
 * Find a user by id.
 * @param {string} id user identifier
 * @returns {object|undefined} the user
 */
function findUser(id) {
  return users.get(id);
}

router.get('/', (req, res) => {
  const { limit } = req.query;
  res.json(Array.from(users.values()).slice(0, Number(limit) || 20));
});

router.get('/:id', (req, res) => {
  const user = findUser(req.params.id);
  if (!user) {
    return res.status(404).json({ error: 'User not found' });
  }
  res.json(user);
});

router.post('/', (req, res) => {
  const { name, email } = req.body;
  if (!email) return res.status(400).json({ error: 'email is required' });
  const user = { id: String(users.size + 1), name, email };
  users.set(user.id, user);
  res.status(201).json(user);
});

module.exports = router;
