import React from 'react';

/**
 * Reusable Glassmorphism Card
 */
export default function GlassCard({
  title,
  subtitle,
  icon,
  className = '',
  children,
  onClick
}) {
  return (
    <div 
      className={`glass-card ${onClick ? 'clickable' : ''} ${className}`}
      onClick={onClick}
    >
      {(title || icon) && (
        <div className="card-header">
          {icon && <span className="card-icon">{icon}</span>}
          <div className="card-title-group">
            {title && <h3 className="card-title">{title}</h3>}
            {subtitle && <p className="card-subtitle">{subtitle}</p>}
          </div>
        </div>
      )}
      <div className="card-body">
        {children}
      </div>
    </div>
  );
}
