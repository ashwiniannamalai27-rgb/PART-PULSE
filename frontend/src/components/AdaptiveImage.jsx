import React, { useState } from 'react'

export default function AdaptiveImage({
  src,
  alt,
  fallback,
  className = '',
  imageClassName = '',
  eager = false,
  fallbackLabel = 'Illustrative image',
}) {
  const [failed, setFailed] = useState(false)

  return (
    <div className={`adaptive-image ${className}`}>
      {failed ? (
        <div className="adaptive-image-fallback" role="img" aria-label={alt}>
          {fallback ? <img src={fallback} alt="" aria-hidden="true" /> : <span aria-hidden="true">PP</span>}
          <small>{fallbackLabel}</small>
        </div>
      ) : (
        <img
          className={imageClassName}
          src={src}
          alt={alt}
          loading={eager ? 'eager' : 'lazy'}
          fetchPriority={eager ? 'high' : 'auto'}
          onError={() => setFailed(true)}
        />
      )}
    </div>
  )
}
