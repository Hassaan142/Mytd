import React from 'react';
import InfiniteScroll from 'react-infinite-scroll-component';
import { PaginationState } from 'modules/measurements/typedefs';

type Props = {
  children: React$Node,
  limit: number,
  setOffset: Function,
  hasMore: Function,
  isLoading: boolean,
  paginationState: PaginationState,
  setPaginationState: Function,
};

const MeasurementLazyLoader = (props: Props) => {
  const {
    children,
    limit,
    setOffset,
    hasMore,
    isLoading,
    paginationState,
    setPaginationState,
    ...rest
  } = props;

  const handleGotoPage = (page) => {
    const offset = page * limit - limit;
    setOffset(offset);
  };

  const loadMore = () => {
    if (isLoading) return;

    if (hasMore()) {
      handleGotoPage(paginationState.page);
      setPaginationState((prevState) => ({
        ...prevState,
        page: prevState.page + 1,
      }));
    }
  };

  return (
    <>
      <InfiniteScroll
        dataLength={paginationState.measurements.length}
        next={loadMore}
        hasMore={hasMore}
        scrollThreshold={1}
        style={{ overflow: 'none' }}
        scrollableTarget="scrollableDiv"
        {...rest}
      >
        {children}
      </InfiniteScroll>
    </>
  );
};
export default React.memo(MeasurementLazyLoader);
