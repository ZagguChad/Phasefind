import React from 'react';

/**
 * Custom styled search bar
 */
export default function SearchBar({
  value,
  onChange,
  placeholder = 'Search memories...',
  className = ''
}) {
  return (
    <div className={`search-bar-container ${className}`}>
      <span className="search-bar-icon">🔍</span>
      <input
        type="text"
        className="search-bar-input"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder}
      />
    </div>
  );
}
